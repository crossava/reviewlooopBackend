from fastapi import APIRouter

from app.api.deps import CurrentReviewer, SessionDep
from app.api.schemas.auth import OrganizerLogin, ReviewerRead, TokenRead
from app.services import reviewer as reviewer_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/organizer")
async def login_organizer(body: OrganizerLogin, session: SessionDep) -> TokenRead:
    organizer, token = await reviewer_service.login_organizer(
        session, secret=body.secret, name=body.name
    )
    return TokenRead(access_token=token, reviewer=ReviewerRead.model_validate(organizer))


@router.get("/me")
async def me(reviewer: CurrentReviewer) -> ReviewerRead:
    return ReviewerRead.model_validate(reviewer)
