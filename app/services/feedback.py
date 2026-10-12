"""Приём обратной связи: текст и/или голос плюс оценки проверяющего по критериям.

Сервис ничего не оценивает сам — только проверяет, что оценки полны и лежат в шкале кампании.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import Conflict, NotFound, Unprocessable
from app.domain.enums import AssignmentStatus, CampaignStatus, FeedbackKind
from app.dto.feedback import FeedbackData, ScoreData
from app.integrations.file_storage import LocalFileStorage
from app.models import Campaign, Feedback, Reviewer
from app.repositories import assignment as assignment_repo
from app.repositories import campaign as campaign_repo
from app.repositories import feedback as feedback_repo
from app.repositories import reviewer as reviewer_repo
from app.repositories import work as work_repo
from app.services import queue as queue_service

_FALLBACK_AUDIO_MIME = "application/octet-stream"


def _validate_scores(campaign: Campaign, scores: Sequence[ScoreData]) -> None:
    expected = {criterion.id for criterion in campaign.criteria}
    given = [score.criterion_id for score in scores]
    if len(given) != len(set(given)) or set(given) != expected:
        raise Unprocessable("Нужна ровно одна оценка по каждому критерию кампании")
    for score in scores:
        if not campaign.scale_min <= score.value <= campaign.scale_max:
            raise Unprocessable(
                f"Оценка должна быть в пределах шкалы {campaign.scale_min}–{campaign.scale_max}"
            )


def _audio_mime(content_type: str) -> str:
    """Тип записи без параметров. MediaRecorder в браузере отдаёт audio/* или video/webm."""
    mime = content_type.split(";")[0].strip().lower()
    if not (mime.startswith("audio/") or mime == "video/webm"):
        raise Unprocessable("Голосовой фидбек должен быть аудиозаписью")
    return mime


async def submit_feedback(
    session: AsyncSession,
    reviewer: Reviewer,
    assignment_id: uuid.UUID,
    data: FeedbackData,
    storage: LocalFileStorage,
) -> Feedback:
    assignment = await queue_service.get_own_assignment(session, reviewer, assignment_id)
    # Замок на работе — тот же, что у выдачи из очереди: пока идёт приём фидбека, работу нельзя
    # перевыдать другому, а «время истекло» решается уже после того, как перевыдача завершилась.
    await work_repo.lock_work(session, assignment.work_id)
    assignment = await queue_service.get_own_assignment(
        session, reviewer, assignment_id, for_update=True
    )
    campaign = await campaign_repo.get_campaign(session, assignment.campaign_id)
    if campaign is None:
        raise NotFound("Выдача не найдена")
    now = datetime.now(UTC)

    if assignment.status is AssignmentStatus.DONE:
        raise Conflict("Обратная связь по этой работе уже отправлена")
    if campaign.status is not CampaignStatus.ACTIVE:
        raise Conflict("Кампания не запущена или уже завершена")
    if assignment.status is not AssignmentStatus.IN_PROGRESS or not queue_service.is_lock_alive(
        assignment, campaign, now
    ):
        raise Conflict("Время на проверку истекло — возьмите работу из очереди заново")

    _validate_scores(campaign, data.scores)
    text = (data.text or "").strip() or None
    transcript = (data.transcript or "").strip() or None
    if text is None and data.audio is None:
        raise Unprocessable("Добавьте текстовый комментарий или голосовую запись")

    audio_path = audio_mime = None
    if data.audio is not None:
        audio_mime = _audio_mime(data.audio.content_type)
        stored = await storage.save(
            data.audio.chunks, subdir="feedback", original_name=data.audio.original_name
        )
        audio_path = stored.path

    try:
        feedback = await feedback_repo.add_feedback(
            session,
            assignment_id=assignment.id,
            kind=FeedbackKind.VOICE if audio_path else FeedbackKind.TEXT,
            text=text,
            transcript=transcript,
            audio_path=audio_path,
            audio_mime=audio_mime,
            scores=data.scores,
        )
        assignment.status = AssignmentStatus.DONE
        assignment.completed_at = now
        await session.commit()
    except BaseException:
        if audio_path:
            storage.delete(audio_path)
        raise
    return feedback


async def get_feedback_audio(
    session: AsyncSession, reviewer: Reviewer, feedback_id: uuid.UUID, storage: LocalFileStorage
) -> tuple[Path, str]:
    """Путь к записи и её тип. Доступ — автору фидбека и организатору-владельцу кампании."""
    feedback = await feedback_repo.get_feedback(session, feedback_id)
    assignment = feedback and await assignment_repo.get_assignment(session, feedback.assignment_id)
    if feedback is None or assignment is None:
        raise NotFound("Запись не найдена")

    member = await reviewer_repo.get_member(session, assignment.member_id)
    is_author = member is not None and member.reviewer_id == reviewer.id
    if not is_author and not await campaign_repo.is_owner(
        session, campaign_id=assignment.campaign_id, owner_id=reviewer.id
    ):
        raise NotFound("Запись не найдена")
    if not feedback.audio_path:
        raise NotFound("У этой обратной связи нет голосовой записи")
    return storage.resolve(feedback.audio_path), feedback.audio_mime or _FALLBACK_AUDIO_MIME
