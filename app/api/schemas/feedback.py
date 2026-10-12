import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, StrictInt, TypeAdapter

from app.api.schemas.common import ReadModel
from app.domain.enums import FeedbackKind

if TYPE_CHECKING:
    from app.models import Feedback


class ScoreInput(BaseModel):
    criterion_id: uuid.UUID
    value: StrictInt


# Оценки приходят JSON-строкой в поле multipart-формы (рядом с аудиофайлом).
SCORES_ADAPTER = TypeAdapter(list[ScoreInput])


class ScoreRead(ReadModel):
    criterion_id: uuid.UUID
    value: int


class FeedbackRead(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    kind: FeedbackKind
    text: str | None
    transcript: str | None
    has_audio: bool
    scores: list[ScoreRead]
    created_at: datetime

    @classmethod
    def from_feedback(cls, feedback: "Feedback") -> "FeedbackRead":
        return cls(
            id=feedback.id,
            assignment_id=feedback.assignment_id,
            kind=feedback.kind,
            text=feedback.text,
            transcript=feedback.transcript,
            has_audio=feedback.audio_path is not None,
            scores=[ScoreRead.model_validate(score) for score in feedback.scores],
            created_at=feedback.created_at,
        )
