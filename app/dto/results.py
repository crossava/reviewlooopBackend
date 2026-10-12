import uuid
from dataclasses import dataclass
from datetime import datetime

from app.domain.aggregation import Stats
from app.domain.enums import FeedbackKind
from app.models import Campaign, Work


@dataclass(frozen=True, slots=True)
class ReviewResult:
    feedback_id: uuid.UUID
    reviewer_name: str
    kind: FeedbackKind
    text: str | None
    transcript: str | None
    has_audio: bool
    created_at: datetime
    scores: dict[uuid.UUID, int]  # критерий → оценка проверяющего
    average: float | None  # средний балл этого отзыва


@dataclass(frozen=True, slots=True)
class CriterionResult:
    criterion_id: uuid.UUID
    title: str
    stats: Stats


@dataclass(frozen=True, slots=True)
class WorkResult:
    work: Work
    reviews: list[ReviewResult]
    criteria: list[CriterionResult]
    overall: Stats  # по средним баллам отзывов: mean — балл работы, stddev — разброс проверяющих


@dataclass(frozen=True, slots=True)
class ResultsSummary:
    works_total: int
    works_reviewed: int
    reviews_done: int
    reviews_in_progress: int
    reviews_expected: int
    members_total: int
    members_joined: int


@dataclass(frozen=True, slots=True)
class CampaignResults:
    campaign: Campaign
    summary: ResultsSummary
    works: list[WorkResult]
