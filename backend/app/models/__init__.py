"""Database tables. Importing this package registers all of them with SQLAlchemy."""

from app.models.base import SCHEMA, Base
from app.models.customers import Customer, CustomerStatus, DataSource, Subscription
from app.models.operations import (
    AuditLog,
    DataIngestionJob,
    JobStatus,
    Notification,
    NotificationKind,
    RiskLimitSetting,
)
from app.models.predictions import CustomerPrediction, ModelMetric, ModelVersion
from app.models.retention import (
    ActionStatus,
    CampaignCustomer,
    CampaignOutcome,
    CampaignStatus,
    CustomerResponse,
    CustomerSegment,
    RecommendationStatus,
    RetentionCampaign,
    RetentionRecommendation,
    SegmentMember,
    SegmentRun,
)
from app.models.users import ROLE_IDS, RefreshToken, Role, RoleName, User

__all__ = [
    "ROLE_IDS",
    "SCHEMA",
    "ActionStatus",
    "AuditLog",
    "Base",
    "CampaignCustomer",
    "CampaignOutcome",
    "CampaignStatus",
    "Customer",
    "CustomerPrediction",
    "CustomerResponse",
    "CustomerSegment",
    "CustomerStatus",
    "DataIngestionJob",
    "DataSource",
    "JobStatus",
    "ModelMetric",
    "ModelVersion",
    "Notification",
    "NotificationKind",
    "RecommendationStatus",
    "RefreshToken",
    "RetentionCampaign",
    "RetentionRecommendation",
    "RiskLimitSetting",
    "Role",
    "RoleName",
    "SegmentMember",
    "SegmentRun",
    "Subscription",
    "User",
]
