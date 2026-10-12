import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import AssignmentStatus
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column


class Assignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Выдача работы участнику кампании. locked_at — момент взятия в работу."""

    __tablename__ = "assignments"
    __table_args__ = (
        UniqueConstraint("work_id", "member_id"),
        Index(None, "campaign_id", "status"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    work_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("works.id", ondelete="CASCADE"), index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaign_members.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[AssignmentStatus] = enum_column(
        AssignmentStatus, default=AssignmentStatus.PENDING
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
