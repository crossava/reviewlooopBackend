import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import Role
from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, enum_column


class CampaignMember(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Участник кампании с персональным инвайтом. reviewer_id пуст, пока инвайт не принят."""

    __tablename__ = "campaign_members"
    __table_args__ = (UniqueConstraint("campaign_id", "reviewer_id"),)

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), index=True
    )
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reviewers.id"), index=True)
    role: Mapped[Role] = enum_column(Role)
    display_name: Mapped[str] = mapped_column(String(200))
    invite_token: Mapped[str] = mapped_column(String(64), unique=True)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
