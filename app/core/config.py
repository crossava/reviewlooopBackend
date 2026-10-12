from functools import lru_cache
from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET_KEY = "dev-secret-key-change-me-in-production-0123456789"
_DEV_ORGANIZER_SECRET = "organizer"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://reviewloop:reviewloop@localhost:5433/reviewloop"
    test_database_url: str = (
        "postgresql+asyncpg://reviewloop:reviewloop@localhost:5433/reviewloop_test"
    )
    debug: bool = False
    environment: Literal["development", "production"] = "development"

    # Значения по умолчанию — только для локальной разработки; в production обязаны быть свои.
    secret_key: str = _DEV_SECRET_KEY
    organizer_secret: str = _DEV_ORGANIZER_SECRET
    access_token_ttl_hours: int = 24 * 14

    upload_dir: str = "uploads"
    max_upload_mb: int = 25

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @model_validator(mode="after")
    def _no_dev_secrets_in_production(self) -> Self:
        if self.environment == "production" and (
            self.secret_key == _DEV_SECRET_KEY or self.organizer_secret == _DEV_ORGANIZER_SECRET
        ):
            raise ValueError("В production задайте собственные SECRET_KEY и ORGANIZER_SECRET")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
