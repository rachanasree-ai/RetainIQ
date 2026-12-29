import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models import (
    ActionStatus,
    CampaignCustomer,
    CampaignStatus,
    CustomerResponse,
    RecommendationStatus,
    RetentionRecommendation,
)
from app.schemas.common import ApiModel
from app.schemas.customers import InputModel
from app.services.campaigns import CampaignRecord

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=100)]
Goal = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
CAUTION = (
    "There is no comparison group, so these figures do not prove that the campaign caused "
    "anybody to stay."
)


class CampaignIn(InputModel):
    name: Name
    goal: Goal | None = None
    starts_on: date
    ends_on: date


class CampaignUpdate(InputModel):
    """Send only what changes. The status goes from draft to active to completed."""

    name: Name = ""
    goal: Goal | None = None
    starts_on: date = date.min
    ends_on: date = date.max
    status: CampaignStatus = CampaignStatus.DRAFT


class CampaignOut(BaseModel):
    id: uuid.UUID
    name: str
    goal: str | None
    status: CampaignStatus
    starts_on: date
    ends_on: date
    created_at: datetime
    customers: int
    contacted: int

    @classmethod
    def build(cls, record: CampaignRecord) -> Self:
        campaign = record.campaign
        return cls(
            id=campaign.id,
            name=campaign.name,
            goal=campaign.goal,
            status=campaign.status,
            starts_on=campaign.starts_on,
            ends_on=campaign.ends_on,
            created_at=campaign.created_at,
            customers=record.customers,
            contacted=record.contacted,
        )


class AddCustomers(InputModel):
    """Either name the customers, or take those with the highest expected loss."""

    customer_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=200)] | None = None
    highest_loss: int | None = Field(default=None, ge=1, le=200)
    segment_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _one_way(self) -> Self:
        if (self.customer_ids is None) == (self.highest_loss is None):
            raise ValueError("Send either customer_ids or highest_loss")
        return self


class AddedOut(BaseModel):
    added: int


class OutcomeIn(InputModel):
    customer_response: CustomerResponse
    retained: bool | None = Field(default=None, description="Leave empty until it is known")
    observed_on: date


class OutcomeOut(ApiModel):
    customer_response: CustomerResponse
    retained: bool | None
    observed_on: date


class MemberUpdate(InputModel):
    manager_id: uuid.UUID | None = None
    action_status: ActionStatus = ActionStatus.CONTACTED


class ManagerOut(ApiModel):
    id: uuid.UUID
    full_name: str


class MemberOut(BaseModel):
    id: uuid.UUID
    customer_id: uuid.UUID
    external_id: str
    manager: ManagerOut | None
    action_status: ActionStatus
    contacted_at: datetime | None
    monthly_charges: Decimal
    estimated_monthly_loss: Decimal
    recommendation_id: uuid.UUID | None
    recommendation_status: RecommendationStatus | None
    outcome: OutcomeOut | None

    @classmethod
    def build(cls, member: CampaignCustomer, advice: RetentionRecommendation | None) -> Self:
        return cls(
            id=member.id,
            customer_id=member.customer_id,
            external_id=member.customer.external_id,
            manager=ManagerOut.model_validate(member.manager) if member.manager else None,
            action_status=member.action_status,
            contacted_at=member.contacted_at,
            monthly_charges=member.monthly_charges,
            estimated_monthly_loss=member.estimated_monthly_loss,
            recommendation_id=advice.id if advice else None,
            recommendation_status=advice.status if advice else None,
            outcome=OutcomeOut.model_validate(member.outcome) if member.outcome else None,
        )


class EstimateOut(ApiModel):
    """Fixed on the day each customer joined the campaign."""

    customers: int
    monthly_revenue_at_start: Decimal
    estimated_monthly_loss: Decimal


class ObservedOut(ApiModel):
    """Only what people recorded."""

    contacted: int
    responses: dict[CustomerResponse, int]
    retained: int
    left: int
    not_known_yet: int
    retained_monthly_revenue: Decimal
    lost_monthly_revenue: Decimal


class PerformanceOut(BaseModel):
    estimated: EstimateOut
    observed: ObservedOut
    note: str = CAUTION
