import uuid
from dataclasses import dataclass
from typing import NamedTuple

from sqlalchemy import Select, func, insert, select, text
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from app.models import (
    SCHEMA,
    Customer,
    CustomerPrediction,
    CustomerStatus,
    SegmentMember,
    Subscription,
)

# The newest prediction of every customer.
_newest = (
    select(CustomerPrediction)
    .ext(distinct_on(CustomerPrediction.customer_id))
    .order_by(
        CustomerPrediction.customer_id,
        CustomerPrediction.predicted_at.desc(),
        CustomerPrediction.id.desc(),
    )
    .subquery()
)
LatestPrediction = aliased(CustomerPrediction, _newest)

SORT_COLUMNS = {
    "external_id": Customer.external_id,
    "created_at": Customer.created_at,
    "monthly_charges": Subscription.monthly_charges,
    "tenure_months": Subscription.tenure_months,
    "churn_probability": LatestPrediction.churn_probability,
}


class CustomerRecord(NamedTuple):
    customer: Customer
    subscription: Subscription
    prediction: CustomerPrediction | None


@dataclass(frozen=True)
class CustomerFilter:
    search: str | None = None
    status: str | None = None
    risk: str | None = None
    contract: str | None = None
    plan: str | None = None
    segment_id: int | None = None


def customers_with_details(*columns) -> Select:
    """Existing customers joined to their current subscription and newest prediction."""
    return (
        select(*(columns or (Customer, Subscription, LatestPrediction)))
        .select_from(Customer)
        .join(Subscription, (Subscription.customer_id == Customer.id) & Subscription.is_current)
        .outerjoin(LatestPrediction, LatestPrediction.customer_id == Customer.id)
        .where(Customer.deleted_at.is_(None))
    )


class CustomerRepository:
    def __init__(self, session: Session):
        self._session = session

    def get(self, customer_id: uuid.UUID) -> CustomerRecord | None:
        row = self._session.execute(
            customers_with_details().where(Customer.id == customer_id)
        ).one_or_none()
        return CustomerRecord(*row) if row else None

    def page(
        self, filters: CustomerFilter, *, sort: str, page: int, page_size: int
    ) -> tuple[list[CustomerRecord], int]:
        total = self._session.scalar(_apply(customers_with_details(func.count()), filters)) or 0
        column = SORT_COLUMNS[sort.removeprefix("-")]
        order = column.desc() if sort.startswith("-") else column.asc()
        query = (
            _apply(customers_with_details(), filters)
            # The ID breaks ties, so no customer appears on two pages.
            .order_by(order.nulls_last(), Customer.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return [CustomerRecord(*row) for row in self._session.execute(query)], total

    def matching(self, filters: CustomerFilter) -> list[CustomerRecord]:
        query = _apply(customers_with_details(), filters).order_by(Customer.external_id)
        return [CustomerRecord(*row) for row in self._session.execute(query)]

    def active(self) -> list[CustomerRecord]:
        return self.matching(CustomerFilter(status=CustomerStatus.ACTIVE))

    def existing_external_ids(self) -> set[str]:
        query = select(Customer.external_id).where(Customer.deleted_at.is_(None))
        return set(self._session.scalars(query))

    def add_many(self, customers: list[dict], subscriptions: list[dict]) -> None:
        if customers:
            self._session.execute(insert(Customer), customers)
            self._session.execute(insert(Subscription), subscriptions)
            # PostgreSQL plans queries from statistics, which a large import makes outdated.
            self._session.execute(text(f"ANALYZE {SCHEMA}.customers, {SCHEMA}.subscriptions"))


def _apply(query: Select, filters: CustomerFilter) -> Select:
    if filters.search:
        # autoescape: % and _ in a search are ordinary characters, not wildcards.
        query = query.where(Customer.external_id.icontains(filters.search, autoescape=True))
    if filters.status:
        query = query.where(Customer.status == filters.status)
    if filters.risk:
        query = query.where(LatestPrediction.risk_category == filters.risk)
    if filters.contract:
        query = query.where(Subscription.contract_type == filters.contract)
    if filters.plan:
        query = query.where(Subscription.internet_service == filters.plan)
    if filters.segment_id:
        members = select(SegmentMember.customer_id).where(
            SegmentMember.segment_id == filters.segment_id
        )
        query = query.where(Customer.id.in_(members))
    return query
