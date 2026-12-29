from dataclasses import asdict
from decimal import Decimal

from fastapi import APIRouter

from app.api.deps import CurrentUser, PageNumber, PageSize, SessionDep
from app.schemas.common import Page
from app.schemas.revenue import ExposureRow, PriorityRow, RevenueSummary
from app.services.revenue import ExposureGroup, RevenueService

router = APIRouter(prefix="/revenue", tags=["Revenue"])


@router.get("/summary")
def revenue_summary(_: CurrentUser, session: SessionDep) -> RevenueSummary:
    return RevenueSummary(**asdict(RevenueService(session).summary()))


@router.get("/exposure")
def revenue_exposure(
    group_by: ExposureGroup, _: CurrentUser, session: SessionDep
) -> list[ExposureRow]:
    rows = RevenueService(session).exposure(group_by)
    return [ExposureRow(group=name, **asdict(figures)) for name, figures in rows]


@router.get("/priorities")
def contact_priorities(
    _: CurrentUser, session: SessionDep, page: PageNumber = 1, page_size: PageSize = 25
) -> Page[PriorityRow]:
    records, total = RevenueService(session).priorities(page=page, page_size=page_size)
    items = [
        PriorityRow(
            customer_id=customer.id,
            external_id=customer.external_id,
            churn_probability=prediction.churn_probability,
            risk_category=prediction.risk_category,
            monthly_charges=subscription.monthly_charges,
            expected_monthly_loss=(
                Decimal(str(prediction.churn_probability)) * subscription.monthly_charges
            ).quantize(Decimal("0.01")),
        )
        for customer, subscription, prediction in records
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)
