import uuid

from fastapi import APIRouter, status

from app.api.deps import AdminOrManager, CurrentUser, PageNumber, PageSize, SessionDep
from app.models import ActionStatus
from app.schemas.campaigns import (
    AddCustomers,
    AddedOut,
    CampaignIn,
    CampaignOut,
    CampaignUpdate,
    EstimateOut,
    ManagerOut,
    MemberOut,
    MemberUpdate,
    ObservedOut,
    OutcomeIn,
    PerformanceOut,
)
from app.schemas.common import Page
from app.services.campaigns import CampaignService

router = APIRouter(tags=["Campaigns"])


@router.get("/campaigns")
def list_campaigns(
    _: CurrentUser, session: SessionDep, page: PageNumber = 1, page_size: PageSize = 25
) -> Page[CampaignOut]:
    found, total = CampaignService(session).page(page=page, page_size=page_size)
    items = [CampaignOut.build(record) for record in found]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
def create_campaign(body: CampaignIn, user: CurrentUser, session: SessionDep) -> CampaignOut:
    return CampaignOut.build(CampaignService(session).create(user, **body.model_dump()))


@router.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: uuid.UUID, _: CurrentUser, session: SessionDep) -> CampaignOut:
    return CampaignOut.build(CampaignService(session).get(campaign_id))


@router.patch("/campaigns/{campaign_id}")
def update_campaign(
    campaign_id: uuid.UUID, body: CampaignUpdate, user: CurrentUser, session: SessionDep
) -> CampaignOut:
    changes = body.model_dump(exclude_unset=True)
    return CampaignOut.build(CampaignService(session).update(user, campaign_id, changes))


@router.get("/campaigns/{campaign_id}/customers")
def list_campaign_customers(
    campaign_id: uuid.UUID,
    _: CurrentUser,
    session: SessionDep,
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[MemberOut]:
    """Highest estimated loss first."""
    found, total = CampaignService(session).members(campaign_id, page=page, page_size=page_size)
    items = [MemberOut.build(*row) for row in found]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/campaigns/{campaign_id}/customers", status_code=status.HTTP_201_CREATED)
def add_campaign_customers(
    campaign_id: uuid.UUID, body: AddCustomers, user: CurrentUser, session: SessionDep
) -> AddedOut:
    """Customers without a score, or already in an unfinished campaign, are left out."""
    added = CampaignService(session).add_customers(user, campaign_id, **body.model_dump())
    return AddedOut(added=added)


@router.get("/campaigns/{campaign_id}/performance")
def campaign_performance(
    campaign_id: uuid.UUID, _: CurrentUser, session: SessionDep
) -> PerformanceOut:
    """What was estimated and what was observed, never mixed into one figure."""
    result = CampaignService(session).performance(campaign_id)
    return PerformanceOut(
        estimated=EstimateOut.model_validate(result), observed=ObservedOut.model_validate(result)
    )


@router.patch("/campaign-customers/{member_id}")
def update_campaign_customer(
    member_id: uuid.UUID, body: MemberUpdate, user: AdminOrManager, session: SessionDep
) -> MemberOut:
    """Assign a manager, or mark the customer as contacted by a person."""
    service = CampaignService(session)
    if "manager_id" in body.model_fields_set:
        service.assign(user, member_id, body.manager_id)
    if "action_status" in body.model_fields_set and body.action_status == ActionStatus.CONTACTED:
        service.mark_contacted(user, member_id)
    return MemberOut.build(*service.member(member_id))


@router.delete("/campaign-customers/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_campaign_customer(
    member_id: uuid.UUID, user: AdminOrManager, session: SessionDep
) -> None:
    CampaignService(session).remove(user, member_id)


@router.put("/campaign-customers/{member_id}/outcome")
def record_outcome(
    member_id: uuid.UUID, body: OutcomeIn, user: AdminOrManager, session: SessionDep
) -> MemberOut:
    service = CampaignService(session)
    service.record_outcome(
        user,
        member_id,
        response=body.customer_response,
        retained=body.retained,
        observed_on=body.observed_on,
    )
    return MemberOut.build(*service.member(member_id))


@router.get("/managers")
def list_managers(_: CurrentUser, session: SessionDep) -> list[ManagerOut]:
    """People to whom a campaign customer can be assigned."""
    return [ManagerOut.model_validate(user) for user in CampaignService(session).managers()]
