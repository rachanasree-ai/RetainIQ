"""Revenue figures. Every one covers active customers only.

Expected loss adds up probability x monthly charge: an average outcome over many customers.
High-risk revenue is the full charge of everyone in the High category: the size of a group.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Numeric, Select, cast, func
from sqlalchemy.orm import Session

from app.ml.risk import RiskCategory
from app.models import Customer, CustomerStatus, Subscription
from app.repositories.customers import CustomerRecord, LatestPrediction, customers_with_details

_charge = Subscription.monthly_charges
EXPECTED_LOSS = cast(LatestPrediction.churn_probability, Numeric) * _charge
_high = LatestPrediction.risk_category == RiskCategory.HIGH


class ExposureGroup(StrEnum):
    PLAN = "plan"
    CONTRACT = "contract"
    PAYMENT = "payment_method"
    RISK = "risk"


GROUP_COLUMNS = {
    ExposureGroup.PLAN: Subscription.internet_service,
    ExposureGroup.CONTRACT: Subscription.contract_type,
    ExposureGroup.PAYMENT: Subscription.payment_method,
    ExposureGroup.RISK: LatestPrediction.risk_category,
}


@dataclass(frozen=True)
class RevenueFigures:
    customers: int
    scored_customers: int
    monthly_revenue: Decimal
    unscored_revenue: Decimal
    expected_monthly_loss: Decimal
    high_risk_customers: int
    high_risk_revenue: Decimal


class RevenueService:
    def __init__(self, session: Session):
        self._session = session

    def summary(self) -> RevenueFigures:
        return RevenueFigures(*self._session.execute(_active(*_figures())).one())

    def exposure(self, group: ExposureGroup) -> list[tuple[str | None, RevenueFigures]]:
        """The same figures for each group, highest expected loss first."""
        column = GROUP_COLUMNS[group]
        rows = self._session.execute(_active(column, *_figures()).group_by(column)).all()
        result = [(row[0], RevenueFigures(*row[1:])) for row in rows]
        return sorted(result, key=lambda item: item[1].expected_monthly_loss, reverse=True)

    def priorities(self, *, page: int, page_size: int) -> tuple[list[CustomerRecord], int]:
        """Whom to contact first: a likely loss of a large charge comes before a small one."""
        scored = LatestPrediction.id.is_not(None)
        total = self._session.scalar(_active(func.count()).where(scored)) or 0
        query = (
            _active(Customer, Subscription, LatestPrediction)
            .where(scored)
            .order_by(EXPECTED_LOSS.desc(), Customer.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return [CustomerRecord(*row) for row in self._session.execute(query)], total


def _active(*columns) -> Select:
    return customers_with_details(*columns).where(Customer.status == CustomerStatus.ACTIVE)


def _figures() -> list:
    def money(expression):
        return func.round(func.coalesce(expression, 0), 2)

    unscored = LatestPrediction.id.is_(None)
    return [
        func.count(),
        func.count(LatestPrediction.id),
        money(func.sum(_charge)),
        money(func.sum(_charge).filter(unscored)),
        money(func.sum(EXPECTED_LOSS)),
        func.count().filter(_high),
        money(func.sum(_charge).filter(_high)),
    ]
