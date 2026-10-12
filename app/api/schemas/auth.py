import uuid
from typing import Literal

from pydantic import BaseModel

from app.api.schemas.common import Name, ReadModel
from app.domain.enums import Role


class OrganizerLogin(BaseModel):
    secret: str
    name: Name


class ReviewerRead(ReadModel):
    id: uuid.UUID
    display_name: str
    role: Role


class TokenRead(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    reviewer: ReviewerRead
