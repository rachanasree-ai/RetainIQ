import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.ml.risk import RiskCategory
from app.models import CustomerStatus, DataSource, JobStatus
from app.schemas.common import ApiModel
from app.services.customer_mapping import ADDONS

# Starts with a letter or digit, so a spreadsheet never reads an exported ID as a formula.
EXTERNAL_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,49}$"

ExternalId = Annotated[str, StringConstraints(strip_whitespace=True, pattern=EXTERNAL_ID_PATTERN)]
Contract = Literal["Month-to-month", "One year", "Two year"]
InternetService = Literal["DSL", "Fiber optic", "No"]
PaymentMethod = Literal[
    "Bank transfer (automatic)", "Credit card (automatic)", "Electronic check", "Mailed check"
]
Money = Annotated[Decimal, Field(ge=0, decimal_places=2)]


class InputModel(BaseModel):
    """Rejects unknown fields, so a misspelled name is an error instead of being ignored."""

    model_config = ConfigDict(extra="forbid")


class ServiceOptions(InputModel):
    phone_service: bool
    multiple_lines: bool = False
    online_security: bool = False
    online_backup: bool = False
    device_protection: bool = False
    tech_support: bool = False
    streaming_tv: bool = False
    streaming_movies: bool = False


class SubscriptionIn(InputModel):
    contract_type: Contract
    internet_service: InternetService
    payment_method: PaymentMethod
    paperless_billing: bool
    tenure_months: int = Field(ge=0, le=600)
    monthly_charges: Annotated[Money, Field(le=10_000)]
    total_charges: Annotated[Money, Field(le=1_000_000)] | None = None
    service_options: ServiceOptions

    @model_validator(mode="after")
    def _services_must_agree(self) -> Self:
        options = self.service_options
        if self.internet_service == "No" and any(getattr(options, name) for name in ADDONS):
            raise ValueError("Internet add-ons need an internet service")
        if options.multiple_lines and not options.phone_service:
            raise ValueError("Multiple lines need a phone service")
        return self


class CustomerIn(InputModel):
    external_id: ExternalId
    gender: Literal["Female", "Male"] | None = None
    is_senior: bool | None = None
    has_partner: bool | None = None
    has_dependents: bool | None = None
    status: CustomerStatus = CustomerStatus.ACTIVE
    subscription: SubscriptionIn


class CustomerUpdate(InputModel):
    """Send only what changes. A subscription is replaced as a whole and the old one is kept."""

    gender: Literal["Female", "Male"] | None = None
    is_senior: bool | None = None
    has_partner: bool | None = None
    has_dependents: bool | None = None
    status: CustomerStatus = CustomerStatus.ACTIVE
    subscription: SubscriptionIn | None = None


class SubscriptionOut(ApiModel):
    contract_type: str | None
    internet_service: str | None
    payment_method: str | None
    paperless_billing: bool | None
    tenure_months: int | None
    monthly_charges: Decimal
    total_charges: Decimal | None
    service_options: dict[str, bool | None]


class LatestPrediction(ApiModel):
    id: int
    churn_probability: float
    risk_category: RiskCategory
    contact_recommended: bool
    predicted_at: datetime


class CustomerOut(ApiModel):
    id: uuid.UUID
    external_id: str
    gender: str | None
    is_senior: bool | None
    has_partner: bool | None
    has_dependents: bool | None
    status: CustomerStatus
    data_source: DataSource
    created_at: datetime
    updated_at: datetime
    subscription: SubscriptionOut
    latest_prediction: LatestPrediction | None


class IngestionJobOut(ApiModel):
    id: uuid.UUID
    file_name: str
    status: JobStatus
    rows_added: int
    rows_skipped: int
    issues: list[dict]
    created_at: datetime
