import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, one_of

CONTRACTS = ["Month-to-month", "One year", "Two year"]
INTERNET_SERVICES = ["DSL", "Fiber optic", "No"]
PAYMENT_METHODS = [
    "Bank transfer (automatic)",
    "Credit card (automatic)",
    "Electronic check",
    "Mailed check",
]


class CustomerStatus(StrEnum):
    ACTIVE = "active"
    CHURNED = "churned"


class DataSource(StrEnum):
    DEMO = "telco_dataset"
    IMPORT = "import"
    MANUAL = "manual"


class Customer(Timestamps, Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(one_of("status", list(CustomerStatus)), name="status"),
        CheckConstraint(one_of("data_source", list(DataSource)), name="data_source"),
        CheckConstraint(one_of("gender", ["Female", "Male"]), name="gender"),
        # A deleted customer's ID may be used again.
        Index(
            "uq_customers_external_id",
            "external_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    external_id: Mapped[str] = mapped_column(String(50))
    gender: Mapped[str | None] = mapped_column(String(10))
    is_senior: Mapped[bool | None]
    has_partner: Mapped[bool | None]
    has_dependents: Mapped[bool | None]
    status: Mapped[str] = mapped_column(String(20), default=CustomerStatus.ACTIVE)
    data_source: Mapped[str] = mapped_column(String(20))
    deleted_at: Mapped[datetime | None]

    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="customer")


class Subscription(Timestamps, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(one_of("contract_type", CONTRACTS), name="contract_type"),
        CheckConstraint(one_of("internet_service", INTERNET_SERVICES), name="internet_service"),
        CheckConstraint(one_of("payment_method", PAYMENT_METHODS), name="payment_method"),
        CheckConstraint("tenure_months >= 0", name="tenure_not_negative"),
        CheckConstraint("monthly_charges >= 0", name="monthly_not_negative"),
        CheckConstraint("total_charges >= 0", name="total_not_negative"),
        Index("ix_subscriptions_customer_id", "customer_id"),
        Index(
            "uq_subscriptions_one_current",
            "customer_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(Customer.id))
    contract_type: Mapped[str | None] = mapped_column(String(20))
    internet_service: Mapped[str | None] = mapped_column(String(20))
    payment_method: Mapped[str | None] = mapped_column(String(40))
    paperless_billing: Mapped[bool | None]
    service_options: Mapped[dict[str, bool | None]] = mapped_column(JSONB)
    tenure_months: Mapped[int | None]
    # Money uses exact decimals, never floating point.
    monthly_charges: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    total_charges: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    is_current: Mapped[bool] = mapped_column(default=True)

    customer: Mapped[Customer] = relationship(back_populates="subscriptions")
