import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.ml.drift import DriftLevel
from app.ml.features import MODEL_FEATURES
from app.models import CustomerPrediction, CustomerStatus, NotificationKind, RoleName
from app.repositories.customers import CustomerRecord, CustomerRepository
from app.repositories.predictions import PredictionRepository
from app.services import audit, risk_limits
from app.services.customer_mapping import frame_for_model
from app.services.customers import CustomerService
from app.services.model_provider import ModelProvider
from app.services.monitoring import MonitoringService
from app.services.notifications import notify, users_with_role

HISTORY_LIMIT = 100


@dataclass(frozen=True)
class ScoringRun:
    scored: int
    model_version: str
    predicted_at: datetime
    risk_counts: dict[str, int]
    newly_high_risk: int


class PredictionService:
    def __init__(self, session: Session, models: ModelProvider):
        self._session = session
        self._models = models
        self._predictions = PredictionRepository(session)

    def score_one(self, user_id: uuid.UUID, customer_id: uuid.UUID) -> CustomerPrediction:
        record = CustomerService(self._session).get(customer_id)
        if record.customer.status != CustomerStatus.ACTIVE:
            raise ConflictError("This customer has already left, so there is nothing to predict")
        self._score([record])
        audit.record(self._session, user_id, "score", "customer", customer_id)
        self._session.commit()
        return self._predictions.history(customer_id, limit=1)[0]

    def score_all(self, user_id: uuid.UUID | None) -> ScoringRun:
        run = self._score(CustomerRepository(self._session).active())
        self._predictions.refresh_statistics()
        audit.record(self._session, user_id, "score_all", "customer", None, {"scored": run.scored})
        self._send_notifications(run)
        self._session.commit()
        return run

    def history(self, customer_id: uuid.UUID) -> list[CustomerPrediction]:
        CustomerService(self._session).get(customer_id)  # 404 for an unknown customer
        return self._predictions.history(customer_id, HISTORY_LIMIT)

    def get(self, prediction_id: int) -> CustomerPrediction:
        prediction = self._predictions.get(prediction_id)
        if prediction is None:
            raise NotFoundError("Prediction not found")
        return prediction

    def _send_notifications(self, run: ScoringRun) -> None:
        if run.newly_high_risk:
            count = run.newly_high_risk
            notify(
                self._session,
                users_with_role(self._session, RoleName.ADMIN, RoleName.MANAGER),
                NotificationKind.HIGH_RISK,
                f"{count} {'customer' if count == 1 else 'customers'} moved to High risk",
                "/customers?status=active&risk=High&sort=-churn_probability",
            )
        if MonitoringService(self._session).drift().level == DriftLevel.DRIFT:
            notify(
                self._session,
                users_with_role(self._session, RoleName.ADMIN, RoleName.ANALYST),
                NotificationKind.DRIFT,
                "The customers now look different from those at the first scoring",
                "/monitoring",
                once=True,
            )

    def _score(self, records: list[CustomerRecord]) -> ScoringRun:
        version, predictor = self._models.active(self._session)
        now = datetime.now(UTC)
        if not records:
            return ScoringRun(0, version.version, now, {}, 0)

        frame = frame_for_model((r.customer, r.subscription) for r in records)
        limits = risk_limits.current(self._session, self._models.settings)
        results = predictor.predict(frame, **asdict(limits)).to_dict(orient="records")
        contributions = predictor.contributions(frame).round(6).to_dict(orient="records")
        # Missing values become null: NaN is not valid JSON.
        inputs = frame[MODEL_FEATURES].astype(object).where(frame[MODEL_FEATURES].notna(), None)

        rows = [
            {
                "customer_id": record.customer.id,
                "model_version_id": version.id,
                "churn_probability": result["churn_probability"],
                "risk_category": result["risk_category"],
                "contact_recommended": result["contact_recommended"],
                "monthly_charges_at_scoring": record.subscription.monthly_charges,
                "input_features": features,
                "contributions": contribution,
                "predicted_at": now,
            }
            for record, result, features, contribution in zip(
                records, results, inputs.to_dict(orient="records"), contributions, strict=True
            )
        ]
        self._predictions.add_many(rows)
        newly_high = sum(
            row["risk_category"] == "High"
            and (record.prediction is None or record.prediction.risk_category != "High")
            for record, row in zip(records, rows, strict=True)
        )
        counts = Counter(row["risk_category"] for row in rows)
        return ScoringRun(len(rows), version.version, now, dict(counts), newly_high)
