from dataclasses import dataclass

from app.models import Campaign, CampaignMember


@dataclass(frozen=True, slots=True)
class InviteInfo:
    member: CampaignMember
    campaign: Campaign


@dataclass(frozen=True, slots=True)
class Membership:
    member: CampaignMember
    campaign: Campaign
    done_count: int
