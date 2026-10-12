import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import CampaignMode, CampaignStatus
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column

if TYPE_CHECKING:
    from app.models.criterion import Criterion


class Campaign(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Запуск проверки: режим, шкала, критерии."""

    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("scale_min < scale_max", name="scale_range"),
        CheckConstraint("n_reviews_per_work >= 1", name="n_reviews_positive"),
        CheckConstraint("lock_timeout_minutes >= 1", name="lock_timeout_positive"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviewers.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    mode: Mapped[CampaignMode] = enum_column(CampaignMode)
    status: Mapped[CampaignStatus] = enum_column(CampaignStatus, default=CampaignStatus.DRAFT)
    scale_min: Mapped[int] = mapped_column(default=1)
    scale_max: Mapped[int] = mapped_column(default=5)
    n_reviews_per_work: Mapped[int] = mapped_column(default=1)
    lock_timeout_minutes: Mapped[int] = mapped_column(default=30)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    criteria: Mapped[list["Criterion"]] = relationship(
        lazy="selectin", order_by="Criterion.position", passive_deletes=True
    )
