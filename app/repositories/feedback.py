import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import FeedbackKind
from app.dto.feedback import ScoreData
from app.models import Feedback, FeedbackScore


async def get_feedback(session: AsyncSession, feedback_id: uuid.UUID) -> Feedback | None:
    return await session.get(Feedback, feedback_id)


async def add_feedback(
    session: AsyncSession,
    *,
    assignment_id: uuid.UUID,
    kind: FeedbackKind,
    text: str | None,
    transcript: str | None,
    audio_path: str | None,
    audio_mime: str | None,
    scores: Sequence[ScoreData],
) -> Feedback:
    feedback = Feedback(
        assignment_id=assignment_id,
        kind=kind,
        text=text,
        transcript=transcript,
        audio_path=audio_path,
        audio_mime=audio_mime,
        scores=[
            FeedbackScore(criterion_id=score.criterion_id, value=score.value) for score in scores
        ],
    )
    session.add(feedback)
    await session.flush()
    return feedback
