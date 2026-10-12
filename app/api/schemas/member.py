import uuid
from datetime import datetime

from pydantic import BaseModel

from app.api.schemas.common import Name, ReadModel
from app.domain.enums import Role


class MemberCreate(BaseModel):
    display_name: Name


class MemberRead(ReadModel):
    id: uuid.UUID
    display_name: str
    role: Role
    invite_token: str
    joined_at: datetime | None
