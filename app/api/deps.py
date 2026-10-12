from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import async_session_factory
from app.core.exceptions import Forbidden, Unauthorized
from app.core.security import decode_access_token
from app.domain.enums import Role
from app.integrations.file_storage import LocalFileStorage
from app.services import reviewer as reviewer_service

if TYPE_CHECKING:
    from app.models import Reviewer

_bearer = HTTPBearer(auto_error=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_current_reviewer(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> "Reviewer":
    if credentials is None:
        raise Unauthorized("Требуется авторизация")
    reviewer_id = decode_access_token(credentials.credentials)
    return await reviewer_service.get_reviewer(session, reviewer_id)


CurrentReviewer = Annotated["Reviewer", Depends(get_current_reviewer)]


async def require_organizer(reviewer: CurrentReviewer) -> "Reviewer":
    if reviewer.role is not Role.ORGANIZER:
        raise Forbidden("Доступно только организатору")
    return reviewer


Organizer = Annotated["Reviewer", Depends(require_organizer)]


def get_file_storage() -> LocalFileStorage:
    settings = get_settings()
    return LocalFileStorage(
        Path(settings.upload_dir), max_bytes=settings.max_upload_mb * 1024 * 1024
    )


FileStorageDep = Annotated[LocalFileStorage, Depends(get_file_storage)]
