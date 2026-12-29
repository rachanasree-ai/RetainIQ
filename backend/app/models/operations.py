import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, one_of
from app.models.users import User


class JobStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"


class DataIngestionJob(Base):
    """The result of one CSV upload."""

    __tablename__ = "data_ingestion_jobs"
    __table_args__ = (CheckConstraint(one_of("status", list(JobStatus)), name="status"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    started_by: Mapped[uuid.UUID] = mapped_column(ForeignKey(User.id), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20))
    rows_added: Mapped[int] = mapped_column(default=0)
    rows_skipped: Mapped[int] = mapped_column(default=0)
    issues: Mapped[list[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuditLog(Base):
    """Who did what, and when. Rows are never changed."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index(None, "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(User.id), index=True)
    action: Mapped[str] = mapped_column(String(50))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    changes: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)

    user: Mapped[User | None] = relationship(lazy="joined")

    @property
    def user_email(self) -> str | None:
        return self.user.email if self.user else None


class NotificationKind(StrEnum):
    HIGH_RISK = "high_risk"
    FAILED_IMPORT = "failed_import"
    DRIFT = "drift"
    ASSIGNED = "assigned"


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(one_of("kind", list(NotificationKind)), name="kind"),
        Index(None, "user_id", "read_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(User.id))
    kind: Mapped[str] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(String(300))
    link: Mapped[str] = mapped_column(String(200))  # a page of the web interface
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RiskLimitSetting(Base):
    """Risk limits chosen by an administrator. Without this row, the values in .env apply."""

    __tablename__ = "risk_limits"
    __table_args__ = (
        CheckConstraint("id = 1", name="one_row"),
        CheckConstraint(
            "0 < medium_from AND medium_from < high_from AND high_from < 1", name="limits_in_order"
        ),
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False, default=1)
    medium_from: Mapped[float]
    high_from: Mapped[float]
    updated_by: Mapped[uuid.UUID] = mapped_column(ForeignKey(User.id))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
