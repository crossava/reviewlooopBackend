import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import ValidationError

from app.api.deps import CurrentReviewer, FileStorageDep, SessionDep
from app.api.schemas.feedback import SCORES_ADAPTER, FeedbackRead
from app.core.exceptions import Unprocessable
from app.dto.feedback import AudioUpload, FeedbackData, ScoreData
from app.services import feedback as feedback_service

router = APIRouter(tags=["feedback"])

_CHUNK_SIZE = 64 * 1024


async def _read_chunks(upload: UploadFile) -> AsyncIterator[bytes]:
    while chunk := await upload.read(_CHUNK_SIZE):
        yield chunk


def _parse_scores(raw: str) -> list[ScoreData]:
    try:
        parsed = SCORES_ADAPTER.validate_json(raw)
    except ValidationError as exc:
        raise Unprocessable(
            "Оценки должны быть списком {criterion_id, value} с целыми значениями"
        ) from exc
    return [ScoreData(criterion_id=item.criterion_id, value=item.value) for item in parsed]


@router.post("/assignments/{assignment_id}/feedback", status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    assignment_id: uuid.UUID,
    session: SessionDep,
    reviewer: CurrentReviewer,
    storage: FileStorageDep,
    scores: Annotated[str, Form()],
    text: Annotated[str | None, Form()] = None,
    transcript: Annotated[str | None, Form()] = None,
    audio: Annotated[UploadFile | None, File()] = None,
) -> FeedbackRead:
    data = FeedbackData(
        scores=_parse_scores(scores),
        text=text,
        transcript=transcript,
        audio=AudioUpload(
            chunks=_read_chunks(audio),
            content_type=audio.content_type or "",
            original_name=audio.filename or "voice",
        )
        if audio is not None
        else None,
    )
    feedback = await feedback_service.submit_feedback(
        session, reviewer, assignment_id, data, storage
    )
    return FeedbackRead.from_feedback(feedback)


@router.get("/feedback/{feedback_id}/audio")
async def download_feedback_audio(
    feedback_id: uuid.UUID, session: SessionDep, reviewer: CurrentReviewer, storage: FileStorageDep
) -> FileResponse:
    path, media_type = await feedback_service.get_feedback_audio(
        session, reviewer, feedback_id, storage
    )
    return FileResponse(path, media_type=media_type)
