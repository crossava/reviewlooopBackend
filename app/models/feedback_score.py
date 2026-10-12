import uuid

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class FeedbackScore(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Оценка по одному критерию. Ставит только проверяющий — сервис её не вычисляет."""

    __tablename__ = "feedback_scores"
    __table_args__ = (UniqueConstraint("feedback_id", "criterion_id"),)

    feedback_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("feedbacks.id", ondelete="CASCADE"), index=True
    )
    criterion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("criteria.id", ondelete="CASCADE"), index=True
    )
    value: Mapped[int]
