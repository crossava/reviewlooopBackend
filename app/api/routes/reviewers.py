import uuid

from fastapi import APIRouter, status

from app.api.deps import Organizer, SessionDep
from app.api.schemas.member import MemberCreate, MemberRead
from app.services import reviewer as reviewer_service

router = APIRouter(tags=["members"])


@router.post("/campaigns/{campaign_id}/members", status_code=status.HTTP_201_CREATED)
async def add_member(
    campaign_id: uuid.UUID, body: MemberCreate, session: SessionDep, organizer: Organizer
) -> MemberRead:
    member = await reviewer_service.add_member(
        session, organizer, campaign_id, display_name=body.display_name
    )
    return MemberRead.model_validate(member)


@router.get("/campaigns/{campaign_id}/members")
async def list_members(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer
) -> list[MemberRead]:
    members = await reviewer_service.list_members(session, organizer, campaign_id)
    return [MemberRead.model_validate(member) for member in members]


@router.delete("/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(member_id: uuid.UUID, session: SessionDep, organizer: Organizer) -> None:
    await reviewer_service.remove_member(session, organizer, member_id)
