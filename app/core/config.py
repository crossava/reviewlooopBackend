from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://reviewloop:reviewloop@localhost:5433/reviewloop"
    test_database_url: str = (
        "postgresql+asyncpg://reviewloop:reviewloop@localhost:5433/reviewloop_test"
    )
    debug: bool = False

    # Значения по умолчанию — только для локальной разработки; в окружении задать свои.
    secret_key: str = "dev-secret-key-change-me-in-production-0123456789"
    organizer_secret: str = "organizer"
    access_token_ttl_hours: int = 24 * 14

    upload_dir: str = "uploads"
    max_upload_mb: int = 25

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
