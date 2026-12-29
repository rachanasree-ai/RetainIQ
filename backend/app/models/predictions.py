import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.ml.risk import RiskCategory
from app.models.base import Base, one_of
from app.models.customers import Customer


class ModelVersion(Base):
    """A trained model that is available to the application. Its file is on disk."""

    __tablename__ = "model_versions"
    __table_args__ = (
        Index(
            "uq_model_versions_one_active",
            "is_active",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    version: Mapped[str] = mapped_column(String(60), unique=True)
    algorithm: Mapped[str] = mapped_column(String(50))
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    decision_threshold: Mapped[float]
    importance: Mapped[dict[str, float]] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(default=False)
    trained_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    metrics: Mapped[list["ModelMetric"]] = relationship(order_by="ModelMetric.id")


class ModelMetric(Base):
    __tablename__ = "model_metrics"
    __table_args__ = (Index(None, "model_version_id", "dataset", "metric_name", unique=True),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey(ModelVersion.id))
    dataset: Mapped[str] = mapped_column(String(30))  # cross_validation or test
    metric_name: Mapped[str] = mapped_column(String(50))
    metric_value: Mapped[float]


class CustomerPrediction(Base):
    """One scoring result. Rows are only ever added, which gives the risk history."""

    __tablename__ = "customer_predictions"
    __table_args__ = (
        CheckConstraint("churn_probability BETWEEN 0 AND 1", name="probability"),
        CheckConstraint(one_of("risk_category", list(RiskCategory)), name="risk_category"),
        Index("ix_customer_predictions_latest", "customer_id", text("predicted_at DESC")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(Customer.id))
    model_version_id: Mapped[int] = mapped_column(ForeignKey(ModelVersion.id), index=True)
    churn_probability: Mapped[float]
    risk_category: Mapped[str] = mapped_column(String(10))
    contact_recommended: Mapped[bool]
    monthly_charges_at_scoring: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    input_features: Mapped[dict] = mapped_column(JSONB)
    contributions: Mapped[dict[str, float]] = mapped_column(JSONB)
    predicted_at: Mapped[datetime] = mapped_column(server_default=func.now())

    model_version: Mapped[ModelVersion] = relationship(lazy="joined")
