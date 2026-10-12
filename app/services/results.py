"""Результаты кампании: отзывы и оценки проверяющих плюс агрегаты поверх них."""

import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from statistics import fmean

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.aggregation import summarize
from app.domain.enums import CampaignMode
from app.dto.results import (
    CampaignResults,
    CriterionResult,
    ResultsSummary,
    ReviewResult,
    WorkResult,
)
from app.integrations.sheets_export import build_results_workbook
from app.models import Campaign, Feedback, Reviewer, Work
from app.repositories import results as results_repo
from app.repositories import work as work_repo
from app.services import campaign as campaign_service


def _review(feedback: Feedback, reviewer_name: str) -> ReviewResult:
    scores = {score.criterion_id: score.value for score in feedback.scores}
    return ReviewResult(
        feedback_id=feedback.id,
        reviewer_name=reviewer_name,
        kind=feedback.kind,
        text=feedback.text,
        transcript=feedback.transcript,
        has_audio=feedback.audio_path is not None,
        created_at=feedback.created_at,
        scores=scores,
        average=fmean(scores.values()) if scores else None,
    )


def _work_result(campaign: Campaign, work: Work, reviews: list[ReviewResult]) -> WorkResult:
    return WorkResult(
        work=work,
        reviews=reviews,
        criteria=[
            CriterionResult(
                criterion_id=criterion.id,
                title=criterion.title,
                stats=summarize(
                    review.scores[criterion.id]
                    for review in reviews
                    if criterion.id in review.scores
                ),
            )
            for criterion in campaign.criteria
        ],
        overall=summarize(review.average for review in reviews if review.average is not None),
    )


async def get_results(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> CampaignResults:
    campaign = await campaign_service.get_owned_campaign(session, owner, campaign_id)
    works = await work_repo.list_works(session, campaign.id)

    reviews_by_work: dict[uuid.UUID, list[ReviewResult]] = defaultdict(list)
    for feedback, work_id, reviewer_name in await results_repo.list_reviews(session, campaign.id):
        reviews_by_work[work_id].append(_review(feedback, reviewer_name))
    work_results = [_work_result(campaign, work, reviews_by_work[work.id]) for work in works]

    lock_cutoff = datetime.now(UTC) - timedelta(minutes=campaign.lock_timeout_minutes)
    assignments_total, in_progress = await results_repo.count_assignments(
        session, campaign.id, lock_cutoff=lock_cutoff
    )
    members_total, members_joined = await results_repo.count_members(session, campaign.id)
    expected = (
        assignments_total
        if campaign.mode is CampaignMode.P2P
        else len(works) * campaign.n_reviews_per_work
    )
    summary = ResultsSummary(
        works_total=len(works),
        works_reviewed=sum(1 for result in work_results if result.reviews),
        reviews_done=sum(len(result.reviews) for result in work_results),
        reviews_in_progress=in_progress,
        reviews_expected=expected,
        members_total=members_total,
        members_joined=members_joined,
    )
    return CampaignResults(campaign=campaign, summary=summary, works=work_results)


async def export_results_xlsx(
    session: AsyncSession, owner: Reviewer, campaign_id: uuid.UUID
) -> tuple[bytes, str]:
    """Таблица результатов в xlsx: содержимое файла и имя для скачивания."""
    results = await get_results(session, owner, campaign_id)
    return build_results_workbook(results), f"results-{results.campaign.id}.xlsx"
