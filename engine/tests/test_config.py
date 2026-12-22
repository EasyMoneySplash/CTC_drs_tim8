"""Tests for application configuration."""

from pathlib import Path

import pytest

from ctc_engine.config import ConfigurationError, Settings, load_settings

pytestmark = pytest.mark.unit


def test_valid_settings(settings: Settings) -> None:
    assert settings.app_name == "CTC"
    assert settings.environment == "testing"
    assert settings.engine_port == 5000
    assert settings.postgres_user == "ctc_app"
    assert settings.postgres_port == 5432
    assert settings.redis_port == 6379
    assert settings.redis_database == 0


def test_secret_repr(settings: Settings) -> None:
    representation = repr(settings)

    assert settings.postgres_password not in representation
    assert settings.redis_password not in representation
    assert settings.flask_secret_key not in representation


def test_process_environment(
    environment: dict[str, str],
    secret_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    settings = load_settings(secret_dir=secret_dir)

    assert settings.app_name == "CTC"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CTC_APP_NAME", None),
        ("CTC_APP_NAME", ""),
        ("CTC_APP_NAME", " CTC "),
        ("CTC_POSTGRES_PORT", "invalid"),
        ("CTC_POSTGRES_PORT", "0"),
        ("CTC_POSTGRES_PORT", "65536"),
        ("CTC_REDIS_DATABASE", "16"),
        ("CTC_ENVIRONMENT", "invalid"),
        ("CTC_LOG_LEVEL", "invalid"),
        ("CTC_TIMEZONE", "invalid"),
    ],
)
def test_invalid_setting(
    environment: dict[str, str],
    secret_dir: Path,
    name: str,
    value: str | None,
) -> None:
    if value is None:
        environment.pop(name)
    else:
        environment[name] = value

    with pytest.raises(ConfigurationError, match=name):
        load_settings(environment, secret_dir)


def test_missing_secret(
    environment: dict[str, str],
    secret_dir: Path,
) -> None:
    (secret_dir / "redis_password").unlink()

    with pytest.raises(ConfigurationError, match="redis_password"):
        load_settings(environment, secret_dir)


@pytest.mark.parametrize(
    "value",
    [b"short", b"x" * 64, b"a" * 64 + b"\\n"],
)
def test_invalid_secret(
    environment: dict[str, str],
    secret_dir: Path,
    value: bytes,
) -> None:
    (secret_dir / "redis_password").write_bytes(value)

    with pytest.raises(ConfigurationError, match="redis_password"):
        load_settings(environment, secret_dir)
