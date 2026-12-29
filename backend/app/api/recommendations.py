import uuid

from fastapi import APIRouter, status

from app.api.deps import AdminOrManager, CurrentUser, PageNumber, PageSize, SessionDep
from app.models import RecommendationStatus
from app.schemas.common import Page
from app.schemas.recommendations import DecisionIn, RecommendationOut
from app.services.recommendations import RecommendationService

router = APIRouter(tags=["Retention assistant"])


@router.post("/customers/{customer_id}/recommendations", status_code=status.HTTP_201_CREATED)
def generate_recommendation(
    customer_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> RecommendationOut:
    """Suggest actions and a message, based on the newest score. Replaces an undecided one."""
    return RecommendationOut.build(RecommendationService(session).generate(user, customer_id))


@router.get("/recommendations")
def list_recommendations(
    _: CurrentUser,
    session: SessionDep,
    status: RecommendationStatus | None = None,
    customer_id: uuid.UUID | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[RecommendationOut]:
    """Newest first."""
    found, total = RecommendationService(session).page(
        status=status, customer_id=customer_id, page=page, page_size=page_size
    )
    items = [RecommendationOut.build(item) for item in found]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/recommendations/{recommendation_id}/decision")
def decide(
    recommendation_id: uuid.UUID, body: DecisionIn, user: AdminOrManager, session: SessionDep
) -> RecommendationOut:
    """Record a person's decision. RetainIQ never contacts a customer by itself."""
    decided = RecommendationService(session).decide(
        user,
        recommendation_id,
        approve=body.decision == "approve",
        note=body.note,
        subject=body.subject,
        message=body.message,
    )
    return RecommendationOut.build(decided)
