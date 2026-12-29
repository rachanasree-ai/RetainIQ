import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.ml.drift import DriftLevel
from app.models import NotificationKind
from app.schemas.common import ApiModel, Page
from app.schemas.customers import InputModel


class RiskLimitsIn(InputModel):
    medium_from: float = Field(ge=0.01, le=0.98)
    high_from: float = Field(ge=0.02, le=0.99)


class NotificationOut(ApiModel):
    id: uuid.UUID
    kind: NotificationKind
    message: str
    link: str
    read_at: datetime | None
    created_at: datetime


class NotificationPage(Page[NotificationOut]):
    unread: int


class CommonValue(BaseModel):
    value: str
    share: float


class SegmentProfile(BaseModel):
    customers: int
    average_tenure_months: float | None
    average_monthly_charges: Decimal
    monthly_revenue: Decimal
    average_churn_probability: float | None
    high_risk_customers: int
    expected_monthly_loss: Decimal | None
    most_common_contract: CommonValue | None
    most_common_internet: CommonValue | None


class SegmentOut(ApiModel):
    id: int
    name: str
    profile: SegmentProfile


class SegmentQuality(BaseModel):
    separation: float = Field(description="Silhouette: 1 is perfectly separate, 0 overlaps")
    stability: float = Field(description="1 means the same groups come back every time")


class SegmentRunOut(ApiModel):
    id: int
    created_at: datetime
    customers: int
    quality: SegmentQuality
    segments: list[SegmentOut]


class FeatureDriftOut(ApiModel):
    feature: str
    psi: float
    level: DriftLevel
    before: dict[str, float]
    now: dict[str, float]


class DriftOut(ApiModel):
    model_version: str | None
    first_run: datetime | None
    latest_run: datetime | None
    level: DriftLevel | None
    features: list[FeatureDriftOut]


class HealthOut(ApiModel):
    model_version: str | None
    trained_at: datetime | None
    last_scored_at: datetime | None
    active_customers: int
    scored_by_this_model: int
    left_after_scoring: int
    left_and_flagged: int
    drift_level: DriftLevel | None
    advice: list[str]
