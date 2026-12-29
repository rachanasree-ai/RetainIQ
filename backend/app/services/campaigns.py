"""Plan who is contacted, record what happened, and compare the plan with the facts."""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    ActionStatus,
    CampaignCustomer,
    CampaignOutcome,
    CampaignStatus,
    Customer,
    CustomerStatus,
    NotificationKind,
    RecommendationStatus,
    RetentionCampaign,
    RetentionRecommendation,
    RoleName,
    SegmentMember,
    Subscription,
    User,
)
from app.repositories.customers import CustomerRecord, LatestPrediction, customers_with_details
from app.services import audit
from app.services.advisor import expected_loss
from app.services.notifications import notify
from app.services.recommendations import RecommendationService
from app.services.revenue import EXPECTED_LOSS

NEXT_STATUS = {
    CampaignStatus.DRAFT: CampaignStatus.ACTIVE,
    CampaignStatus.ACTIVE: CampaignStatus.COMPLETED,
}

# The newest recommendation of each customer that still counts.
_newest_advice = (
    select(RetentionRecommendation)
    .where(RetentionRecommendation.status != RecommendationStatus.REPLACED)
    .ext(distinct_on(RetentionRecommendation.customer_id))
    .order_by(
        RetentionRecommendation.customer_id,
        RetentionRecommendation.created_at.desc(),
        RetentionRecommendation.id,
    )
    .subquery()
)
Advice = aliased(RetentionRecommendation, _newest_advice)


@dataclass(frozen=True)
class CampaignRecord:
    campaign: RetentionCampaign
    customers: int
    contacted: int


@dataclass(frozen=True)
class Performance:
    customers: int
    monthly_revenue_at_start: Decimal
    estimated_monthly_loss: Decimal
    contacted: int
    responses: dict[str, int]
    retained: int
    left: int
    not_known_yet: int
    retained_monthly_revenue: Decimal
    lost_monthly_revenue: Decimal


class CampaignService:
    def __init__(self, session: Session):
        self._session = session

    def page(self, *, page: int, page_size: int) -> tuple[list[CampaignRecord], int]:
        total = self._session.scalar(select(func.count()).select_from(RetentionCampaign)) or 0
        query = (
            _with_counts()
            .order_by(RetentionCampaign.created_at.desc(), RetentionCampaign.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return [CampaignRecord(*row) for row in self._session.execute(query)], total

    def get(self, campaign_id: uuid.UUID) -> CampaignRecord:
        row = self._session.execute(
            _with_counts().where(RetentionCampaign.id == campaign_id)
        ).one_or_none()
        if row is None:
            raise NotFoundError("Campaign not found")
        return CampaignRecord(*row)

    def create(
        self, user: User, *, name: str, goal: str | None, starts_on: date, ends_on: date
    ) -> CampaignRecord:
        _check_dates(starts_on, ends_on)
        campaign = RetentionCampaign(
            name=name, goal=goal, starts_on=starts_on, ends_on=ends_on, created_by=user.id
        )
        self._session.add(campaign)
        self._session.flush()
        audit.record(self._session, user.id, "create", "campaign", campaign.id, {"name": name})
        self._session.commit()
        return self.get(campaign.id)

    def update(self, user: User, campaign_id: uuid.UUID, changes: dict) -> CampaignRecord:
        campaign = self._open(campaign_id)
        status = changes.get("status", campaign.status)
        if status != campaign.status:
            if status != NEXT_STATUS[CampaignStatus(campaign.status)]:
                raise ConflictError(f"A campaign cannot go from {campaign.status} to {status}")
            if status == CampaignStatus.ACTIVE and not self.get(campaign_id).customers:
                raise ConflictError("Add customers before starting the campaign")
        _check_dates(
            changes.get("starts_on", campaign.starts_on), changes.get("ends_on", campaign.ends_on)
        )
        for name, value in changes.items():
            setattr(campaign, name, value)
        shown = {name: str(value) for name, value in changes.items()}
        audit.record(self._session, user.id, "update", "campaign", campaign_id, shown)
        self._session.commit()
        return self.get(campaign_id)

    def add_customers(
        self,
        user: User,
        campaign_id: uuid.UUID,
        *,
        customer_ids: list[uuid.UUID] | None = None,
        highest_loss: int | None = None,
        segment_id: int | None = None,
    ) -> int:
        """Add scored, active customers who are not in an unfinished campaign already.

        Each one gets a recommendation to review, unless there is one. Returns how many joined.
        """
        self._open(campaign_id)
        query = _available()
        if customer_ids is not None:
            query = query.where(Customer.id.in_(customer_ids))
        if segment_id is not None:
            members = select(SegmentMember.customer_id).where(
                SegmentMember.segment_id == segment_id
            )
            query = query.where(Customer.id.in_(members))
        if highest_loss is not None:
            query = query.order_by(EXPECTED_LOSS.desc(), Customer.id).limit(highest_loss)
        records = [CustomerRecord(*row) for row in self._session.execute(query)]
        self._session.add_all(
            CampaignCustomer(
                campaign_id=campaign_id,
                customer_id=customer.id,
                monthly_charges=plan.monthly_charges,
                estimated_monthly_loss=expected_loss(
                    prediction.churn_probability, plan.monthly_charges
                ),
            )
            for customer, plan, prediction in records
        )
        ids = [record.customer.id for record in records]
        advised = set(
            self._session.scalars(
                select(Advice.customer_id).where(
                    Advice.customer_id.in_(ids), Advice.status != RecommendationStatus.REJECTED
                )
            )
        )
        RecommendationService(self._session).add_many(
            user, [record.prediction for record in records if record.customer.id not in advised]
        )
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise ConflictError("Somebody else is adding the same customers. Try again.") from error
        audit.record(
            self._session, user.id, "add_customers", "campaign", campaign_id, {"added": len(ids)}
        )
        self._session.commit()
        return len(ids)

    def members(
        self, campaign_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[tuple[CampaignCustomer, RetentionRecommendation | None]], int]:
        total = self.get(campaign_id).customers
        query = (
            _members()
            .where(CampaignCustomer.campaign_id == campaign_id)
            .order_by(CampaignCustomer.estimated_monthly_loss.desc(), CampaignCustomer.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return [tuple(row) for row in self._session.execute(query)], total

    def member(
        self, member_id: uuid.UUID, *, lock: bool = False
    ) -> tuple[CampaignCustomer, RetentionRecommendation | None]:
        query = _members().where(CampaignCustomer.id == member_id)
        if lock:
            query = query.with_for_update(of=CampaignCustomer)
        row = self._session.execute(query.execution_options(populate_existing=True)).one_or_none()
        if row is None:
            raise NotFoundError("This customer is not in a campaign")
        return tuple(row)

    def assign(self, user: User, member_id: uuid.UUID, manager_id: uuid.UUID | None) -> None:
        found, _ = self.member(member_id, lock=True)
        _check_not_completed(found.campaign)
        if manager_id is not None and manager_id not in {m.id for m in self.managers()}:
            raise InvalidInputError("Choose an active manager or administrator")
        if manager_id == found.manager_id:
            return
        found.manager_id = manager_id
        audit.record(
            self._session,
            user.id,
            "assign",
            "campaign_customer",
            member_id,
            {"manager_id": str(manager_id) if manager_id else None},
        )
        if manager_id not in (None, user.id):
            notify(
                self._session,
                [manager_id],
                NotificationKind.ASSIGNED,
                f"You were assigned {found.customer.external_id} in {found.campaign.name}",
                f"/campaigns/{found.campaign_id}",
            )
        self._session.commit()

    def mark_contacted(self, user: User, member_id: uuid.UUID) -> None:
        """Only after a person approved what will be said."""
        found, advice = self.member(member_id, lock=True)
        if found.campaign.status != CampaignStatus.ACTIVE:
            raise ConflictError("Start the campaign first")
        if advice is None or advice.status != RecommendationStatus.APPROVED:
            raise ConflictError("Approve the recommendation of this customer first")
        if found.action_status == ActionStatus.CONTACTED:
            return
        found.action_status = ActionStatus.CONTACTED
        found.contacted_at = datetime.now(UTC)
        audit.record(self._session, user.id, "contact", "campaign_customer", member_id)
        self._session.commit()

    def remove(self, user: User, member_id: uuid.UUID) -> None:
        found, _ = self.member(member_id, lock=True)
        _check_not_completed(found.campaign)
        if found.action_status != ActionStatus.PLANNED:
            raise ConflictError("This customer was contacted, so the record stays")
        audit.record(
            self._session,
            user.id,
            "remove_customer",
            "campaign",
            found.campaign_id,
            {"customer_id": str(found.customer_id)},
        )
        self._session.delete(found)
        self._session.commit()

    def record_outcome(
        self,
        user: User,
        member_id: uuid.UUID,
        *,
        response: str,
        retained: bool | None,
        observed_on: date,
    ) -> None:
        """Allowed after the campaign too, because whether a customer stayed is known later."""
        found, _ = self.member(member_id, lock=True)
        if found.action_status != ActionStatus.CONTACTED:
            raise ConflictError("Mark the customer as contacted first")
        if observed_on > datetime.now().astimezone().date():
            raise InvalidInputError("The outcome cannot be in the future")
        outcome = found.outcome or CampaignOutcome(campaign_customer_id=member_id)
        outcome.customer_response = response
        outcome.retained = retained
        outcome.observed_on = observed_on
        outcome.recorded_by = user.id
        self._session.add(outcome)
        audit.record(
            self._session,
            user.id,
            "record_outcome",
            "campaign_customer",
            member_id,
            {"response": response, "retained": retained},
        )
        self._session.commit()

    def performance(self, campaign_id: uuid.UUID) -> Performance:
        self.get(campaign_id)
        members = self._session.scalars(
            select(CampaignCustomer).where(CampaignCustomer.campaign_id == campaign_id)
        ).all()
        contacted = [member for member in members if member.contacted_at]
        outcomes = [member.outcome for member in contacted if member.outcome]
        stayed = [m for m in contacted if m.outcome and m.outcome.retained is True]
        left = [m for m in contacted if m.outcome and m.outcome.retained is False]
        return Performance(
            customers=len(members),
            monthly_revenue_at_start=_total(m.monthly_charges for m in members),
            estimated_monthly_loss=_total(m.estimated_monthly_loss for m in members),
            contacted=len(contacted),
            responses=dict(Counter(outcome.customer_response for outcome in outcomes)),
            retained=len(stayed),
            left=len(left),
            not_known_yet=len(contacted) - len(stayed) - len(left),
            retained_monthly_revenue=_total(m.monthly_charges for m in stayed),
            lost_monthly_revenue=_total(m.monthly_charges for m in left),
        )

    def managers(self) -> list[User]:
        """People who may contact customers."""
        query = select(User).where(User.is_active).order_by(User.full_name, User.id)
        allowed = (RoleName.MANAGER, RoleName.ADMIN)
        return [user for user in self._session.scalars(query) if user.role_name in allowed]

    def _open(self, campaign_id: uuid.UUID) -> RetentionCampaign:
        """Lock the campaign, so that its status cannot change while it is being edited."""
        campaign = self._session.scalar(
            select(RetentionCampaign).where(RetentionCampaign.id == campaign_id).with_for_update()
        )
        if campaign is None:
            raise NotFoundError("Campaign not found")
        _check_not_completed(campaign)
        return campaign


def _with_counts() -> Select:
    customers = func.count(CampaignCustomer.id)
    return (
        select(
            RetentionCampaign,
            customers,
            customers.filter(CampaignCustomer.contacted_at.is_not(None)),
        )
        .outerjoin(CampaignCustomer, CampaignCustomer.campaign_id == RetentionCampaign.id)
        .group_by(RetentionCampaign.id)
    )


def _members() -> Select:
    return select(CampaignCustomer, Advice).outerjoin(
        Advice, Advice.customer_id == CampaignCustomer.customer_id
    )


def _available() -> Select:
    """Nobody is contacted by two campaigns at once."""
    busy = (
        select(CampaignCustomer.customer_id)
        .join(RetentionCampaign, RetentionCampaign.id == CampaignCustomer.campaign_id)
        .where(RetentionCampaign.status != CampaignStatus.COMPLETED)
    )
    return customers_with_details(Customer, Subscription, LatestPrediction).where(
        Customer.status == CustomerStatus.ACTIVE,
        LatestPrediction.id.is_not(None),
        Customer.id.not_in(busy),
    )


def _check_dates(starts_on: date, ends_on: date) -> None:
    if ends_on < starts_on:
        raise InvalidInputError("The campaign must not end before it starts")


def _check_not_completed(campaign: RetentionCampaign) -> None:
    if campaign.status == CampaignStatus.COMPLETED:
        raise ConflictError("This campaign is completed and can no longer change")


def _total(values) -> Decimal:
    return sum(values, Decimal("0.00"))
