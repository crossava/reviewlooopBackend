from dataclasses import dataclass
from datetime import datetime

from app.models import Assignment, Campaign, CampaignMember, Work


@dataclass(frozen=True, slots=True)
class ClaimedAssignment:
    assignment: Assignment
    work: Work
    lock_expires_at: datetime | None


@dataclass(frozen=True, slots=True)
class QueueState:
    campaign: Campaign
    member: CampaignMember
    current: ClaimedAssignment | None
    done_count: int
    available_count: int
