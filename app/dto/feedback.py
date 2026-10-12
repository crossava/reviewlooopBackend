import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScoreData:
    criterion_id: uuid.UUID
    value: int


@dataclass(frozen=True, slots=True)
class AudioUpload:
    chunks: AsyncIterator[bytes]
    content_type: str
    original_name: str


@dataclass(frozen=True, slots=True)
class FeedbackData:
    scores: Sequence[ScoreData]
    text: str | None = None
    transcript: str | None = None
    audio: AudioUpload | None = None
