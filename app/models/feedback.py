import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import FeedbackKind
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column

if TYPE_CHECKING:
    from app.models.feedback_score import FeedbackScore


class Feedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Обратная связь по выдаче: текст и/или голос. Одна на выдачу."""

    __tablename__ = "feedbacks"
    __table_args__ = (
        CheckConstraint("text is not null or audio_path is not null", name="has_content"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"), unique=True
    )
    kind: Mapped[FeedbackKind] = enum_column(FeedbackKind)
    text: Mapped[str | None] = mapped_column(Text)
    audio_path: Mapped[str | None] = mapped_column(Text)
    audio_mime: Mapped[str | None] = mapped_column(String(100))
    transcript: Mapped[str | None] = mapped_column(Text)

    scores: Mapped[list["FeedbackScore"]] = relationship(lazy="selectin", passive_deletes=True)
