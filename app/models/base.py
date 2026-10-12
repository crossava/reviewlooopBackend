import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, MappedColumn, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    # Серверные значения (updated_at) подтягиваются через RETURNING и при UPDATE:
    # иначе чтение истёкшего атрибута в async-сессии падает с MissingGreenlet.
    __mapper_args__ = {"eager_defaults": True}


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


def _utcnow() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    # Время ставит приложение: now() в Postgres — это начало транзакции, и строки, созданные
    # в одной транзакции, получили бы одинаковый created_at (ломает порядок «кто раньше»).
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )


def enum_column[E: StrEnum](
    enum_cls: type[E], *, default: E | None = None, nullable: bool = False
) -> MappedColumn[E]:
    """Перечисление строкой (без PG ENUM — его значения больно менять миграциями)."""
    return mapped_column(
        Enum(
            enum_cls,
            native_enum=False,
            length=20,
            values_callable=lambda members: [member.value for member in members],
        ),
        default=default,
        nullable=nullable,
    )
