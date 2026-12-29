"""Recommendations, segments and campaigns: everything that follows a prediction."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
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

from app.models.base import Base, Timestamps, one_of
from app.models.customers import Customer
from app.models.predictions import CustomerPrediction
from app.models.users import User


class RecommendationStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REPLACED = "replaced"  # a newer one was made before anybody decided


class RetentionRecommendation(Base):
    """What to offer a customer. Nothing may be done with it until a person approves it."""

    __tablename__ = "retention_recommendations"
    __table_args__ = (
        CheckConstraint(one_of("status", list(RecommendationStatus)), name="status"),
        # Every decision has a person behind it.
        CheckConstraint(
            "status NOT IN ('approved', 'rejected') "
            "OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="decision_has_reviewer",
        ),
        Index("ix_retention_recommendations_customer", "customer_id", text("created_at DESC")),
        Index("ix_retention_recommendations_status", "status", text("created_at DESC")),
        Index(
            "uq_retention_recommendations_one_pending",
            "customer_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(Customer.id))
    prediction_id: Mapped[int] = mapped_column(ForeignKey(CustomerPrediction.id))
    content: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(10), default=RecommendationStatus.PENDING)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey(User.id))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(User.id))
    reviewed_at: Mapped[datetime | None]
    review_note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    customer: Mapped[Customer] = relationship(lazy="joined")
    prediction: Mapped[CustomerPrediction] = relationship(lazy="joined")
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewed_by], lazy="joined")


class SegmentRun(Base):
    """One calculation of the segments. Only the newest is kept."""

    __tablename__ = "segment_runs"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey(User.id))
    customers: Mapped[int]
    quality: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    segments: Mapped[list["CustomerSegment"]] = relationship(
        order_by="CustomerSegment.id", passive_deletes=True
    )


class CustomerSegment(Base):
    __tablename__ = "customer_segments"

    id: Mapped[int] = mapped_column(Identity(), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey(SegmentRun.id, ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    profile: Mapped[dict] = mapped_column(JSONB)


class SegmentMember(Base):
    """A table of its own, so that a customer's record does not change when segments do."""

    __tablename__ = "segment_members"

    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(Customer.id), primary_key=True)
    segment_id: Mapped[int] = mapped_column(
        ForeignKey(CustomerSegment.id, ondelete="CASCADE"), index=True
    )


class CampaignStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"


class ActionStatus(StrEnum):
    PLANNED = "planned"
    CONTACTED = "contacted"


class CustomerResponse(StrEnum):
    ACCEPTED = "accepted"
    DECLINED = "declined"
    NO_ANSWER = "no_answer"


class RetentionCampaign(Timestamps, Base):
    __tablename__ = "retention_campaigns"
    __table_args__ = (
        CheckConstraint(one_of("status", list(CampaignStatus)), name="status"),
        CheckConstraint("ends_on >= starts_on", name="dates_in_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    goal: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(10), default=CampaignStatus.DRAFT)
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey(User.id))


class CampaignCustomer(Timestamps, Base):
    """A customer in a campaign. The estimate is fixed on the day the customer joined."""

    __tablename__ = "campaign_customers"
    __table_args__ = (
        CheckConstraint(one_of("action_status", list(ActionStatus)), name="action_status"),
        Index("uq_campaign_customers_once", "campaign_id", "customer_id", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(RetentionCampaign.id))
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(Customer.id), index=True)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(User.id), index=True)
    action_status: Mapped[str] = mapped_column(String(10), default=ActionStatus.PLANNED)
    contacted_at: Mapped[datetime | None]
    monthly_charges: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    estimated_monthly_loss: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    campaign: Mapped[RetentionCampaign] = relationship(lazy="joined")
    customer: Mapped[Customer] = relationship(lazy="joined")
    manager: Mapped[User | None] = relationship(lazy="joined")
    outcome: Mapped["CampaignOutcome | None"] = relationship(lazy="joined")


class CampaignOutcome(Timestamps, Base):
    """What a person observed. Kept apart from the estimate, so the two never mix."""

    __tablename__ = "campaign_outcomes"
    __table_args__ = (
        CheckConstraint(
            one_of("customer_response", list(CustomerResponse)), name="customer_response"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    campaign_customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(CampaignCustomer.id), unique=True
    )
    customer_response: Mapped[str] = mapped_column(String(10))
    retained: Mapped[bool | None]  # none until it is known
    observed_on: Mapped[date]
    recorded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey(User.id))
