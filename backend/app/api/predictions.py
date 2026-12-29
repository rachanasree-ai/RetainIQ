import uuid
from itertools import pairwise

from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import AdminOrAnalyst, CurrentUser, ModelsDep, SessionDep, SettingsDep
from app.core.errors import NotFoundError
from app.models import ModelVersion
from app.schemas.predictions import (
    ExplanationOut,
    HistoryEntry,
    ImportanceOut,
    ModelOut,
    PredictionOut,
    RiskLimits,
    ScoringRunOut,
    list_factors,
)
from app.services import models as model_service
from app.services.predictions import PredictionService

router = APIRouter(tags=["Predictions"])


@router.post("/customers/{customer_id}/predictions", status_code=status.HTTP_201_CREATED)
def score_customer(
    customer_id: uuid.UUID, user: CurrentUser, session: SessionDep, models: ModelsDep
) -> PredictionOut:
    return PredictionOut.build(PredictionService(session, models).score_one(user.id, customer_id))


@router.get("/customers/{customer_id}/predictions")
def risk_history(
    customer_id: uuid.UUID, _: CurrentUser, session: SessionDep, models: ModelsDep
) -> list[HistoryEntry]:
    """Newest first, with the change since the prediction before it."""
    found = PredictionService(session, models).history(customer_id)
    return [
        HistoryEntry.build(
            current,
            change=current.churn_probability - previous.churn_probability if previous else None,
        )
        for current, previous in pairwise([*found, None])
    ]


@router.post("/predictions/batch", status_code=status.HTTP_201_CREATED)
def score_all_customers(
    user: AdminOrAnalyst, session: SessionDep, models: ModelsDep
) -> ScoringRunOut:
    """Score every active customer with the active model."""
    return ScoringRunOut.model_validate(PredictionService(session, models).score_all(user.id))


@router.get("/predictions/{prediction_id}/explanation")
def explain_prediction(
    prediction_id: int, _: CurrentUser, session: SessionDep, models: ModelsDep
) -> ExplanationOut:
    prediction = PredictionService(session, models).get(prediction_id)
    factors = list_factors(prediction)
    return ExplanationOut(
        prediction_id=prediction.id,
        churn_probability=prediction.churn_probability,
        increasing=[factor for factor in factors if factor.direction == "increases"],
        decreasing=[factor for factor in factors if factor.direction == "decreases"],
    )


@router.get("/models")
def list_models(_: AdminOrAnalyst, session: SessionDep) -> list[ModelOut]:
    query = (
        select(ModelVersion)
        .options(selectinload(ModelVersion.metrics))
        .order_by(ModelVersion.trained_at.desc())
    )
    return [ModelOut.build(model) for model in session.scalars(query)]


@router.post("/models/{model_id}/activate")
def activate_model(model_id: int, user: AdminOrAnalyst, session: SessionDep) -> ModelOut:
    return ModelOut.build(model_service.activate(session, model_id, user.id))


@router.get("/models/active/importance")
def feature_importance(_: CurrentUser, session: SessionDep) -> ImportanceOut:
    model = session.scalar(select(ModelVersion).where(ModelVersion.is_active))
    if model is None:
        raise NotFoundError("No model is active")
    ordered = sorted(model.importance.items(), key=lambda item: -item[1])
    return ImportanceOut(model_version=model.version, importance=dict(ordered))


@router.get("/settings/risk-thresholds")
def risk_limits(_: CurrentUser, session: SessionDep, settings: SettingsDep) -> RiskLimits:
    contact_from = session.scalar(
        select(ModelVersion.decision_threshold).where(ModelVersion.is_active)
    )
    return RiskLimits(
        medium_from=settings.risk_medium_from,
        high_from=settings.risk_high_from,
        contact_from=contact_from,
    )
