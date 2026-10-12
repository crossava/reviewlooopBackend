import uuid
from datetime import datetime

from pydantic import BaseModel

from app.api.schemas.campaign import CampaignRead
from app.api.schemas.common import ReadModel
from app.domain.enums import AssignmentStatus, Role, WorkKind
from app.dto.queue import ClaimedAssignment


class QueueWorkRead(ReadModel):
    """Работа глазами проверяющего — без сведений об авторе."""

    id: uuid.UUID
    title: str
    kind: WorkKind
    url: str | None
    file_name: str | None


class AssignmentRead(BaseModel):
    id: uuid.UUID
    status: AssignmentStatus
    locked_at: datetime | None
    lock_expires_at: datetime | None
    work: QueueWorkRead

    @classmethod
    def from_claimed(cls, claimed: ClaimedAssignment) -> "AssignmentRead":
        return cls(
            id=claimed.assignment.id,
            status=claimed.assignment.status,
            locked_at=claimed.assignment.locked_at,
            lock_expires_at=claimed.lock_expires_at,
            work=QueueWorkRead.model_validate(claimed.work),
        )


class QueueMemberRead(ReadModel):
    id: uuid.UUID
    display_name: str
    role: Role


class QueueStateRead(BaseModel):
    campaign: CampaignRead
    member: QueueMemberRead
    current: AssignmentRead | None
    done_count: int
    available_count: int
