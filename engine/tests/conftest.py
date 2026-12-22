"""Shared Engine test fixtures."""

from pathlib import Path

import pytest

from ctc_engine.config import Settings, load_settings


@pytest.fixture
def environment() -> dict[str, str]:
    """Return valid configuration for isolated tests."""
    return {
        "CTC_APP_NAME": "CTC",
        "CTC_ENVIRONMENT": "testing",
        "CTC_LOG_LEVEL": "INFO",
        "CTC_TIMEZONE": "UTC",
        "CTC_ENGINE_PORT": "5000",
        "CTC_POSTGRES_HOST": "postgres",
        "CTC_POSTGRES_PORT": "5432",
        "CTC_POSTGRES_DATABASE": "ctc_db",
        "CTC_POSTGRES_APP_USER": "ctc_app",
        "CTC_REDIS_HOST": "redis",
        "CTC_REDIS_PORT": "6379",
        "CTC_REDIS_DATABASE": "0",
    }


@pytest.fixture
def secret_dir(tmp_path: Path) -> Path:
    """Create temporary dummy secrets."""
    directory = tmp_path / "secrets"
    directory.mkdir()

    (directory / "postgres_app_password").write_bytes(b"a" * 64)
    (directory / "redis_password").write_bytes(b"b" * 64)
    (directory / "flask_secret_key").write_bytes(b"c" * 64)

    return directory


@pytest.fixture
def settings(environment: dict[str, str], secret_dir: Path) -> Settings:
    """Return validated settings using dummy secrets."""
    return load_settings(environment, secret_dir)
