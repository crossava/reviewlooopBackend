import uuid
from collections.abc import AsyncIterator
from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import ValidationError

from app.api.deps import CurrentReviewer, FileStorageDep, Organizer, SessionDep
from app.api.schemas.work import WorkCreate, WorkRead, WorkUploadFields
from app.core.exceptions import Unprocessable
from app.dto.work import FileWorkData, UrlWorkData
from app.services import work as work_service

router = APIRouter(tags=["works"])

_CHUNK_SIZE = 64 * 1024
_MAX_FILE_NAME = 300


def _fit_file_name(name: str) -> str:
    """Уложить имя файла в лимит колонки, сохранив расширение."""
    name = PurePath(name.replace("\\", "/")).name or "file"
    if len(name) <= _MAX_FILE_NAME:
        return name
    suffix = PurePath(name).suffix[:20]
    return name[: _MAX_FILE_NAME - len(suffix)] + suffix


async def _read_chunks(upload: UploadFile) -> AsyncIterator[bytes]:
    while chunk := await upload.read(_CHUNK_SIZE):
        yield chunk


@router.post("/campaigns/{campaign_id}/works", status_code=status.HTTP_201_CREATED)
async def add_url_work(
    campaign_id: uuid.UUID, body: WorkCreate, session: SessionDep, organizer: Organizer
) -> WorkRead:
    data = UrlWorkData(title=body.title, url=str(body.url), author_name=body.author_name)
    work = await work_service.add_url_work(session, organizer, campaign_id, data)
    return WorkRead.model_validate(work)


@router.post("/campaigns/{campaign_id}/works/upload", status_code=status.HTTP_201_CREATED)
async def upload_file_work(
    campaign_id: uuid.UUID,
    session: SessionDep,
    organizer: Organizer,
    storage: FileStorageDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form()],
    author_name: Annotated[str | None, Form()] = None,
) -> WorkRead:
    try:
        fields = WorkUploadFields(title=title, author_name=author_name or None)
    except ValidationError as exc:
        raise Unprocessable("Проверьте название работы и имя автора") from exc
    data = FileWorkData(
        title=fields.title,
        original_name=_fit_file_name(file.filename or "file"),
        chunks=_read_chunks(file),
        author_name=fields.author_name,
    )
    work = await work_service.add_file_work(session, organizer, campaign_id, data, storage)
    return WorkRead.model_validate(work)


@router.get("/campaigns/{campaign_id}/works")
async def list_works(
    campaign_id: uuid.UUID, session: SessionDep, organizer: Organizer
) -> list[WorkRead]:
    works = await work_service.list_works(session, organizer, campaign_id)
    return [WorkRead.model_validate(work) for work in works]


@router.delete("/works/{work_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_work(
    work_id: uuid.UUID, session: SessionDep, organizer: Organizer, storage: FileStorageDep
) -> None:
    await work_service.delete_work(session, organizer, work_id, storage)


@router.get("/works/{work_id}/file")
async def download_work_file(
    work_id: uuid.UUID, session: SessionDep, reviewer: CurrentReviewer, storage: FileStorageDep
) -> FileResponse:
    path, file_name = await work_service.get_work_file(session, reviewer, work_id, storage)
    return FileResponse(path, filename=file_name)
