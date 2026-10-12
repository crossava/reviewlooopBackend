import uuid
from datetime import datetime

from pydantic import BaseModel, HttpUrl

from app.api.schemas.common import Name, ReadModel, Title
from app.domain.enums import WorkKind


class WorkCreate(BaseModel):
    title: Title
    url: HttpUrl
    author_name: Name | None = None


class WorkUploadFields(BaseModel):
    """Текстовые поля multipart-формы загрузки файла."""

    title: Title
    author_name: Name | None = None


class WorkRead(ReadModel):
    id: uuid.UUID
    title: str
    kind: WorkKind
    url: str | None
    file_name: str | None
    author_name: str | None
    author_member_id: uuid.UUID | None
    created_at: datetime
