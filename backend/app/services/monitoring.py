"""Is the model still fit for use? Nothing here retrains or changes a model."""

from dataclasses import dataclass
from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ml import drift
from app.ml.drift import DriftLevel, FeatureDrift
from app.models import Customer, CustomerPrediction, CustomerStatus, ModelVersion
from app.repositories.customers import LatestPrediction, customers_with_details

OLD_AFTER_DAYS = 180
SCORES_OLD_AFTER_DAYS = 30


@dataclass(frozen=True)
class DriftReport:
    model_version: str | None
    first_run: datetime | None
    latest_run: datetime | None
    level: DriftLevel | None  # none until two scoring runs can be compared
    features: list[FeatureDrift]


@dataclass(frozen=True)
class Health:
    model_version: str | None
    trained_at: datetime | None
    last_scored_at: datetime | None
    active_customers: int
    scored_by_this_model: int
    left_after_scoring: int
    left_and_flagged: int
    drift_level: DriftLevel | None
    advice: list[str]


class MonitoringService:
    def __init__(self, session: Session):
        self._session = session

    def drift(self) -> DriftReport:
        """Compare the active model's first large scoring run with its newest one."""
        model = self._active_model()
        if model is None:
            return DriftReport(None, None, None, None, [])
        runs = self._session.scalars(
            select(CustomerPrediction.predicted_at)
            .where(CustomerPrediction.model_version_id == model.id)
            .group_by(CustomerPrediction.predicted_at)
            .having(func.count() >= drift.MIN_ROWS)
            .order_by(CustomerPrediction.predicted_at)
        ).all()
        if len(runs) < 2:
            first = runs[0] if runs else None
            return DriftReport(model.version, first, None, None, [])
        features = drift.compare(self._inputs(model, runs[0]), self._inputs(model, runs[-1]))
        worst = drift.level_of(features[0].psi)
        return DriftReport(model.version, runs[0], runs[-1], worst, features)

    def health(self) -> Health:
        model = self._active_model()
        model_id = model.id if model else 0  # no model has the number 0
        active, by_this_model = self._session.execute(
            customers_with_details(
                func.count(),
                func.count().filter(LatestPrediction.model_version_id == model_id),
            ).where(Customer.status == CustomerStatus.ACTIVE)
        ).one()
        # Their newest score was made before they left, so it can be checked against the facts.
        left, flagged = self._session.execute(
            customers_with_details(
                func.count(), func.count().filter(LatestPrediction.contact_recommended)
            ).where(Customer.status == CustomerStatus.CHURNED, LatestPrediction.id.is_not(None))
        ).one()
        last = self._session.scalar(
            select(func.max(CustomerPrediction.predicted_at)).where(
                CustomerPrediction.model_version_id == model_id
            )
        )
        level = self.drift().level
        return Health(
            model_version=model.version if model else None,
            trained_at=model.trained_at if model else None,
            last_scored_at=last,
            active_customers=active,
            scored_by_this_model=by_this_model,
            left_after_scoring=left,
            left_and_flagged=flagged,
            drift_level=level,
            advice=_advice(model, last, active - by_this_model, level),
        )

    def _active_model(self) -> ModelVersion | None:
        return self._session.scalar(select(ModelVersion).where(ModelVersion.is_active))

    def _inputs(self, model: ModelVersion, moment: datetime) -> pd.DataFrame:
        rows = self._session.execute(
            select(CustomerPrediction.input_features, CustomerPrediction.churn_probability).where(
                CustomerPrediction.model_version_id == model.id,
                CustomerPrediction.predicted_at == moment,
            )
        )
        return pd.DataFrame([inputs | {drift.SCORE: score} for inputs, score in rows])


def _advice(
    model: ModelVersion | None, last: datetime | None, unscored: int, level: DriftLevel | None
) -> list[str]:
    if model is None:
        return ["No model is in use. Train one and run the seed command."]
    advice = []
    now = datetime.now(UTC)
    if level == DriftLevel.DRIFT:
        advice.append(
            "The customers have changed a lot since the first scoring. Check why, and train the "
            "model again when enough recent outcomes are known."
        )
    elif level == DriftLevel.WATCH:
        advice.append("Some inputs have moved. Look at them again after the next scoring.")
    if (now - model.trained_at).days > OLD_AFTER_DAYS:
        advice.append(f"The model is older than {OLD_AFTER_DAYS} days. Consider training it again.")
    if last is None or (now - last).days > SCORES_OLD_AFTER_DAYS:
        advice.append("The scores are out of date. Score all active customers again.")
    elif unscored:
        advice.append(f"{unscored} active customers have no score from this model yet.")
    return advice
