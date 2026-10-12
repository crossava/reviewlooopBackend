import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, model_validator

from app.api.schemas.common import Name, ReadModel
from app.domain.enums import CampaignMode, CampaignStatus

ScaleValue = Annotated[int, Field(ge=0, le=1000)]
PositiveCount = Annotated[int, Field(ge=1, le=50)]
LockMinutes = Annotated[int, Field(ge=1, le=24 * 60)]


class CampaignCreate(BaseModel):
    title: Name
    description: str | None = None
    mode: CampaignMode
    scale_min: ScaleValue = 1
    scale_max: ScaleValue = 5
    n_reviews_per_work: PositiveCount = 1
    lock_timeout_minutes: LockMinutes = 30

    @model_validator(mode="after")
    def _scale_is_a_range(self) -> Self:
        if self.scale_min >= self.scale_max:
            raise ValueError("scale_min должен быть меньше scale_max")
        return self


class CampaignUpdate(BaseModel):
    title: Name | None = None
    description: str | None = None
    mode: CampaignMode | None = None
    scale_min: ScaleValue | None = None
    scale_max: ScaleValue | None = None
    n_reviews_per_work: PositiveCount | None = None
    lock_timeout_minutes: LockMinutes | None = None


class CriterionInput(BaseModel):
    title: Name
    description: str | None = None


class CriteriaReplace(BaseModel):
    criteria: Annotated[list[CriterionInput], Field(max_length=30)]


class CriterionRead(ReadModel):
    id: uuid.UUID
    title: str
    description: str | None
    position: int


class CampaignRead(ReadModel):
    id: uuid.UUID
    title: str
    description: str | None
    mode: CampaignMode
    status: CampaignStatus
    scale_min: int
    scale_max: int
    n_reviews_per_work: int
    lock_timeout_minutes: int
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    criteria: list[CriterionRead]
