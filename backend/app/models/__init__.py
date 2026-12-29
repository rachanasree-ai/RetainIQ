"""Database tables. Importing this package registers all of them with SQLAlchemy."""

from app.models.base import SCHEMA, Base
from app.models.customers import Customer, CustomerStatus, DataSource, Subscription
from app.models.operations import AuditLog, DataIngestionJob, JobStatus
from app.models.predictions import CustomerPrediction, ModelMetric, ModelVersion
from app.models.users import ROLE_IDS, RefreshToken, Role, RoleName, User

__all__ = [
    "ROLE_IDS",
    "SCHEMA",
    "AuditLog",
    "Base",
    "Customer",
    "CustomerPrediction",
    "CustomerStatus",
    "DataIngestionJob",
    "DataSource",
    "JobStatus",
    "ModelMetric",
    "ModelVersion",
    "RefreshToken",
    "Role",
    "RoleName",
    "Subscription",
    "User",
]
