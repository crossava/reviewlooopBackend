from fastapi import APIRouter

from app.api.deps import CurrentReviewer, SessionDep
from app.api.schemas.auth import ReviewerRead
from app.api.schemas.campaign import CampaignRead
from app.api.schemas.invite import InviteAccept, InviteAccepted, InviteRead, MyCampaignRead
from app.services import reviewer as reviewer_service

router = APIRouter(tags=["invites"])


@router.get("/invites/{invite_token}")
async def preview_invite(invite_token: str, session: SessionDep) -> InviteRead:
    invite = await reviewer_service.get_invite(session, invite_token)
    return InviteRead(
        campaign_id=invite.campaign.id,
        campaign_title=invite.campaign.title,
        campaign_mode=invite.campaign.mode,
        campaign_status=invite.campaign.status,
        display_name=invite.member.display_name,
        role=invite.member.role,
        joined=invite.member.reviewer_id is not None,
    )


@router.post("/invites/{invite_token}/accept")
async def accept_invite(
    invite_token: str, session: SessionDep, body: InviteAccept | None = None
) -> InviteAccepted:
    reviewer, member, token = await reviewer_service.accept_invite(
        session, invite_token, display_name=body.display_name if body else None
    )
    return InviteAccepted(
        access_token=token,
        reviewer=ReviewerRead.model_validate(reviewer),
        campaign_id=member.campaign_id,
    )


@router.get("/my/campaigns")
async def my_campaigns(session: SessionDep, reviewer: CurrentReviewer) -> list[MyCampaignRead]:
    memberships = await reviewer_service.list_my_memberships(session, reviewer)
    return [
        MyCampaignRead(
            campaign=CampaignRead.model_validate(item.campaign),
            member_id=item.member.id,
            role=item.member.role,
            done_count=item.done_count,
        )
        for item in memberships
    ]
