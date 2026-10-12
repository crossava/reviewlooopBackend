import hmac
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import Unauthorized
from app.core.security import create_access_token
from app.domain.enums import Role
from app.models import Reviewer
from app.repositories import reviewer as reviewer_repo


async def login_organizer(session: AsyncSession, *, secret: str, name: str) -> tuple[Reviewer, str]:
    """Вход организатора по общему секрету. Аккаунт — один на имя."""
    expected = get_settings().organizer_secret
    if not hmac.compare_digest(secret.encode(), expected.encode()):
        raise Unauthorized("Неверный секрет организатора")

    organizer = await reviewer_repo.find_organizer_by_name(session, name)
    if organizer is None:
        organizer = await reviewer_repo.add_reviewer(
            session, display_name=name, role=Role.ORGANIZER
        )
    await session.commit()
    return organizer, create_access_token(organizer.id)


async def get_reviewer(session: AsyncSession, reviewer_id: uuid.UUID) -> Reviewer:
    reviewer = await reviewer_repo.get_reviewer(session, reviewer_id)
    if reviewer is None:
        raise Unauthorized("Пользователь не найден")
    return reviewer
