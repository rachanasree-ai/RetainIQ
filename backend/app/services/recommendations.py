import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import (
    Customer,
    CustomerPrediction,
    CustomerStatus,
    RecommendationStatus,
    RetentionRecommendation,
    User,
)
from app.services import advisor, audit
from app.services.customers import CustomerService


class RecommendationService:
    def __init__(self, session: Session):
        self._session = session

    def generate(self, user: User, customer_id: uuid.UUID) -> RetentionRecommendation:
        customer, _, prediction = CustomerService(self._session).get(customer_id)
        if customer.status != CustomerStatus.ACTIVE:
            raise ConflictError("This customer has already left")
        if prediction is None:
            raise ConflictError("Score this customer first: the advice is based on the score")
        self._session.execute(
            update(RetentionRecommendation)
            .where(
                RetentionRecommendation.customer_id == customer_id,
                RetentionRecommendation.status == RecommendationStatus.PENDING,
            )
            .values(status=RecommendationStatus.REPLACED)
        )
        recommendation = self._add(user, prediction)
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise ConflictError("Somebody else just made a recommendation. Reload it.") from error
        audit.record(self._session, user.id, "generate", "recommendation", recommendation.id)
        self._session.commit()
        return self.get(recommendation.id)

    def add_many(self, user: User, predictions: list[CustomerPrediction]) -> int:
        """Many at once, for a campaign."""
        for prediction in predictions:
            self._add(user, prediction)
        return len(predictions)

    def get(self, recommendation_id: uuid.UUID, *, lock: bool = False) -> RetentionRecommendation:
        query = _visible(select(RetentionRecommendation)).where(
            RetentionRecommendation.id == recommendation_id
        )
        if lock:
            query = query.with_for_update(of=RetentionRecommendation)
        found = self._session.scalar(query.execution_options(populate_existing=True))
        if found is None:
            raise NotFoundError("Recommendation not found")
        return found

    def page(
        self,
        *,
        status: RecommendationStatus | None,
        customer_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> tuple[list[RetentionRecommendation], int]:
        conditions = []
        if status:
            conditions.append(RetentionRecommendation.status == status)
        if customer_id:
            conditions.append(RetentionRecommendation.customer_id == customer_id)
        total = self._session.scalar(
            _visible(select(func.count()).select_from(RetentionRecommendation)).where(*conditions)
        )
        query = (
            _visible(select(RetentionRecommendation))
            .join(
                CustomerPrediction, CustomerPrediction.id == RetentionRecommendation.prediction_id
            )
            .where(*conditions)
            .order_by(
                RetentionRecommendation.created_at.desc(),
                # Those from one campaign are created together. The largest loss comes first.
                (
                    CustomerPrediction.churn_probability
                    * CustomerPrediction.monthly_charges_at_scoring
                ).desc(),
                RetentionRecommendation.id,
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._session.scalars(query)), total or 0

    def decide(
        self,
        user: User,
        recommendation_id: uuid.UUID,
        *,
        approve: bool,
        note: str | None,
        subject: str | None,
        message: str | None,
    ) -> RetentionRecommendation:
        """Record a person's decision. The row is locked, so two people cannot both decide."""
        found = self.get(recommendation_id, lock=True)
        if found.status != RecommendationStatus.PENDING:
            raise ConflictError(f"This recommendation is already {found.status}")
        changes: dict[str, object] = {}
        wanted = {"subject": subject, "message": message}
        edits = {k: v for k, v in wanted.items() if v is not None and v != found.content[k]}
        if approve and edits:
            original = {name: found.content[name] for name in edits}
            found.content = found.content | edits | {"original": original}
            changes["edited"] = " and ".join(sorted(edits))
        found.status = RecommendationStatus.APPROVED if approve else RecommendationStatus.REJECTED
        found.reviewed_by = user.id
        found.reviewed_at = datetime.now(UTC)
        found.review_note = note
        action = "approve" if approve else "reject"
        audit.record(self._session, user.id, action, "recommendation", found.id, changes)
        self._session.commit()
        return self.get(found.id)

    def _add(self, user: User, prediction: CustomerPrediction) -> RetentionRecommendation:
        recommendation = RetentionRecommendation(
            customer_id=prediction.customer_id,
            prediction_id=prediction.id,
            content=advisor.draft(prediction).as_dict(),
            created_by=user.id,
        )
        self._session.add(recommendation)
        return recommendation


def _visible(query):
    return query.join(Customer, Customer.id == RetentionRecommendation.customer_id).where(
        Customer.deleted_at.is_(None)
    )
