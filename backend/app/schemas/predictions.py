import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel

from app.ml.risk import RiskCategory
from app.models import CustomerPrediction, ModelVersion
from app.schemas.common import ApiModel

CAUTION = (
    "Contributions show how the model used each feature. They are associations, "
    "not proof of why a customer would leave."
)


class Factor(BaseModel):
    feature: str
    value: str | float | None
    contribution: float
    direction: Literal["increases", "decreases"]


def list_factors(prediction: CustomerPrediction) -> list[Factor]:
    """Strongest first. Features that did not move the score are left out."""
    ordered = sorted(prediction.contributions.items(), key=lambda item: -abs(item[1]))
    return [
        Factor(
            feature=feature,
            value=prediction.input_features.get(feature),
            contribution=value,
            direction="increases" if value > 0 else "decreases",
        )
        for feature, value in ordered
        if value != 0
    ]


class PredictionOut(BaseModel):
    id: int
    customer_id: uuid.UUID
    churn_probability: float
    risk_category: RiskCategory
    contact_recommended: bool
    model_version: str
    predicted_at: datetime
    top_factors: list[Factor]

    @classmethod
    def build(cls, prediction: CustomerPrediction, **extra) -> Self:
        return cls(
            id=prediction.id,
            customer_id=prediction.customer_id,
            churn_probability=prediction.churn_probability,
            risk_category=prediction.risk_category,
            contact_recommended=prediction.contact_recommended,
            model_version=prediction.model_version.version,
            predicted_at=prediction.predicted_at,
            top_factors=list_factors(prediction)[:3],
            **extra,
        )


class HistoryEntry(PredictionOut):
    change: float | None  # compared with the previous prediction


class ExplanationOut(BaseModel):
    prediction_id: int
    churn_probability: float
    increasing: list[Factor]
    decreasing: list[Factor]
    note: str = CAUTION


class ScoringRunOut(ApiModel):
    scored: int
    model_version: str
    predicted_at: datetime
    risk_counts: dict[RiskCategory, int]
    newly_high_risk: int


class ModelOut(BaseModel):
    id: int
    version: str
    algorithm: str
    decision_threshold: float
    is_active: bool
    trained_at: datetime
    metrics: dict[str, dict[str, float]]

    @classmethod
    def build(cls, model: ModelVersion) -> Self:
        metrics: dict[str, dict[str, float]] = {}
        for metric in model.metrics:
            metrics.setdefault(metric.dataset, {})[metric.metric_name] = metric.metric_value
        return cls(
            id=model.id,
            version=model.version,
            algorithm=model.algorithm,
            decision_threshold=model.decision_threshold,
            is_active=model.is_active,
            trained_at=model.trained_at,
            metrics=metrics,
        )


class RiskLimits(BaseModel):
    """Where each risk category starts, and from which probability contact is advised."""

    medium_from: float
    high_from: float
    contact_from: float | None  # comes from the active model; none without one


class ImportanceOut(BaseModel):
    model_version: str
    importance: dict[str, float]
    note: str = CAUTION
