import uuid
from typing import Literal

from pydantic import BaseModel

from app.api.schemas.auth import ReviewerRead
from app.api.schemas.campaign import CampaignRead
from app.api.schemas.common import Name
from app.domain.enums import CampaignMode, CampaignStatus, Role


class InviteRead(BaseModel):
    campaign_id: uuid.UUID
    campaign_title: str
    campaign_mode: CampaignMode
    campaign_status: CampaignStatus
    display_name: str
    role: Role
    joined: bool


class InviteAccept(BaseModel):
    display_name: Name | None = None


class InviteAccepted(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    reviewer: ReviewerRead
    campaign_id: uuid.UUID


class MyCampaignRead(BaseModel):
    campaign: CampaignRead
    member_id: uuid.UUID
    role: Role
    done_count: int
