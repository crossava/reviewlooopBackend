import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentReviewer, SessionDep
from app.api.schemas.campaign import CampaignRead
from app.api.schemas.queue import AssignmentRead, QueueMemberRead, QueueStateRead
from app.services import queue as queue_service

router = APIRouter(tags=["queue"])


@router.get("/campaigns/{campaign_id}/queue")
async def queue_state(
    campaign_id: uuid.UUID, session: SessionDep, reviewer: CurrentReviewer
) -> QueueStateRead:
    state = await queue_service.get_state(session, reviewer, campaign_id)
    return QueueStateRead(
        campaign=CampaignRead.model_validate(state.campaign),
        member=QueueMemberRead.model_validate(state.member),
        current=AssignmentRead.from_claimed(state.current) if state.current else None,
        done_count=state.done_count,
        available_count=state.available_count,
    )


@router.post("/campaigns/{campaign_id}/queue/next")
async def claim_next(
    campaign_id: uuid.UUID, session: SessionDep, reviewer: CurrentReviewer
) -> AssignmentRead:
    claimed = await queue_service.claim_next(session, reviewer, campaign_id)
    return AssignmentRead.from_claimed(claimed)


@router.post("/assignments/{assignment_id}/release", status_code=status.HTTP_204_NO_CONTENT)
async def release(assignment_id: uuid.UUID, session: SessionDep, reviewer: CurrentReviewer) -> None:
    await queue_service.release(session, reviewer, assignment_id)
