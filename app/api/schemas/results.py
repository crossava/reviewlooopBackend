import uuid
from datetime import datetime

from pydantic import BaseModel

from app.api.schemas.campaign import CampaignRead
from app.api.schemas.common import ReadModel
from app.api.schemas.feedback import ScoreRead
from app.domain.enums import FeedbackKind, WorkKind
from app.dto.results import CampaignResults, WorkResult


class StatsRead(ReadModel):
    count: int
    mean: float | None
    stddev: float | None
    minimum: float | None
    maximum: float | None


class CriterionStatsRead(StatsRead):
    criterion_id: uuid.UUID
    title: str


class ResultWorkRead(ReadModel):
    id: uuid.UUID
    title: str
    kind: WorkKind
    url: str | None
    file_name: str | None
    author_name: str | None


class ReviewRead(BaseModel):
    feedback_id: uuid.UUID
    reviewer_name: str
    kind: FeedbackKind
    text: str | None
    transcript: str | None
    has_audio: bool
    created_at: datetime
    average: float | None
    scores: list[ScoreRead]


class WorkResultRead(BaseModel):
    work: ResultWorkRead
    reviews_count: int
    overall: StatsRead
    criteria: list[CriterionStatsRead]
    reviews: list[ReviewRead]

    @classmethod
    def from_result(cls, result: WorkResult) -> "WorkResultRead":
        order = [item.criterion_id for item in result.criteria]
        return cls(
            work=ResultWorkRead.model_validate(result.work),
            reviews_count=len(result.reviews),
            overall=StatsRead.model_validate(result.overall),
            criteria=[
                CriterionStatsRead(
                    criterion_id=item.criterion_id,
                    title=item.title,
                    count=item.stats.count,
                    mean=item.stats.mean,
                    stddev=item.stats.stddev,
                    minimum=item.stats.minimum,
                    maximum=item.stats.maximum,
                )
                for item in result.criteria
            ],
            reviews=[
                ReviewRead(
                    feedback_id=review.feedback_id,
                    reviewer_name=review.reviewer_name,
                    kind=review.kind,
                    text=review.text,
                    transcript=review.transcript,
                    has_audio=review.has_audio,
                    created_at=review.created_at,
                    average=review.average,
                    scores=[
                        ScoreRead(criterion_id=criterion_id, value=review.scores[criterion_id])
                        for criterion_id in order
                        if criterion_id in review.scores
                    ],
                )
                for review in result.reviews
            ],
        )


class ResultsSummaryRead(ReadModel):
    works_total: int
    works_reviewed: int
    reviews_done: int
    reviews_in_progress: int
    reviews_expected: int
    members_total: int
    members_joined: int


class ResultsRead(BaseModel):
    campaign: CampaignRead
    summary: ResultsSummaryRead
    works: list[WorkResultRead]

    @classmethod
    def from_results(cls, results: CampaignResults) -> "ResultsRead":
        return cls(
            campaign=CampaignRead.model_validate(results.campaign),
            summary=ResultsSummaryRead.model_validate(results.summary),
            works=[WorkResultRead.from_result(result) for result in results.works],
        )
