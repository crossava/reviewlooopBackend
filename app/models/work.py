import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import WorkKind
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column


class Work(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Работа на проверку: ссылка или загруженный файл."""

    __tablename__ = "works"
    __table_args__ = (
        CheckConstraint("url is not null or file_path is not null", name="has_content"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[WorkKind] = enum_column(WorkKind)
    url: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(String(300))
    author_name: Mapped[str | None] = mapped_column(String(200))
    author_member_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("campaign_members.id", ondelete="SET NULL"), index=True
    )
