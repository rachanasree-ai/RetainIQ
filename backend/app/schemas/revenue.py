import uuid
from decimal import Decimal

from pydantic import BaseModel, Field

from app.ml.risk import RiskCategory
from app.schemas.common import ApiModel

ASSUMPTIONS = [
    "Only active customers are counted.",
    "Expected loss assumes that churn probabilities are accurate on average.",
    "A customer either stays at the current charge or leaves completely.",
    "Customers without a prediction count towards revenue but not towards expected loss.",
]


class RevenueOut(ApiModel):
    customers: int
    scored_customers: int
    monthly_revenue: Decimal
    unscored_revenue: Decimal
    expected_monthly_loss: Decimal = Field(description="Sum of probability x monthly charge")
    high_risk_customers: int
    high_risk_revenue: Decimal = Field(description="Full monthly charge of High risk customers")


class RevenueSummary(RevenueOut):
    assumptions: list[str] = ASSUMPTIONS


class ExposureRow(RevenueOut):
    group: str | None


class PriorityRow(BaseModel):
    customer_id: uuid.UUID
    external_id: str
    churn_probability: float
    risk_category: RiskCategory
    monthly_charges: Decimal
    expected_monthly_loss: Decimal
