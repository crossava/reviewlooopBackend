from dataclasses import dataclass
from typing import TypedDict

from app.domain.enums import CampaignMode


@dataclass(frozen=True, slots=True)
class CampaignData:
    title: str
    description: str | None
    mode: CampaignMode
    scale_min: int
    scale_max: int
    n_reviews_per_work: int
    lock_timeout_minutes: int


class CampaignPatch(TypedDict, total=False):
    """Только те поля, которые нужно изменить."""

    title: str
    description: str | None
    mode: CampaignMode
    scale_min: int
    scale_max: int
    n_reviews_per_work: int
    lock_timeout_minutes: int


@dataclass(frozen=True, slots=True)
class CriterionData:
    title: str
    description: str | None = None
