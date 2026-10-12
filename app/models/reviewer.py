from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import Role
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column


class Reviewer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Аккаунт: организатор, эксперт или студент."""

    __tablename__ = "reviewers"

    display_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = enum_column(Role)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
