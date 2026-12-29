import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, StringConstraints

from app.ml.risk import RiskCategory
from app.models import RecommendationStatus, RetentionRecommendation
from app.schemas.customers import InputModel


def _text(minimum: int, maximum: int):
    return StringConstraints(strip_whitespace=True, min_length=minimum, max_length=maximum)


class ActionOut(BaseModel):
    code: str
    title: str
    reason: str


class RecommendationOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    external_id: str
    status: RecommendationStatus
    churn_probability: float
    risk_category: RiskCategory
    monthly_charges: Decimal
    summary: str
    actions: list[ActionOut]
    subject: str
    message: str
    edited: bool
    created_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_note: str | None

    @classmethod
    def build(cls, item: RetentionRecommendation) -> Self:
        content = item.content
        return cls(
            id=item.id,
            customer_id=item.customer_id,
            external_id=item.customer.external_id,
            status=item.status,
            churn_probability=item.prediction.churn_probability,
            risk_category=item.prediction.risk_category,
            monthly_charges=item.prediction.monthly_charges_at_scoring,
            summary=content["summary"],
            actions=content["actions"],
            subject=content["subject"],
            message=content["message"],
            edited="original" in content,
            created_at=item.created_at,
            reviewed_by=item.reviewer.full_name if item.reviewer else None,
            reviewed_at=item.reviewed_at,
            review_note=item.review_note,
        )


class DecisionIn(InputModel):
    """Approve or reject. The text may be corrected while approving."""

    decision: Literal["approve", "reject"]
    note: Annotated[str, _text(1, 500)] | None = None
    subject: Annotated[str, _text(5, 120)] | None = None
    message: Annotated[str, _text(20, 2000)] | None = None
