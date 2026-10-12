import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_development_allows_default_secrets() -> None:
    settings = Settings(_env_file=None)

    assert settings.environment == "development"


def test_production_refuses_default_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production")


def test_production_refuses_default_organizer_secret_alone() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", secret_key="k" * 48)


def test_production_accepts_custom_secrets() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        secret_key="k" * 48,
        organizer_secret="long-organizer-secret",
    )

    assert settings.environment == "production"
