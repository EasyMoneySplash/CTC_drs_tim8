"""Centralized Engine configuration."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


class ConfigurationError(RuntimeError):
    """Raised when required application configuration is invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated application configuration."""

    app_name: str
    environment: str
    log_level: str
    timezone: str
    engine_port: int
    postgres_host: str
    postgres_port: int
    postgres_database: str
    postgres_user: str
    redis_host: str
    redis_port: int
    redis_database: int
    postgres_password: str = field(repr=False)
    redis_password: str = field(repr=False)
    flask_secret_key: str = field(repr=False)


def _required(values: Mapping[str, str], name: str) -> str:
    value = values.get(name)

    if value is None or not value.strip() or value != value.strip():
        raise ConfigurationError(f"Missing or invalid setting: {name}")

    return value


def _number(
    values: Mapping[str, str],
    name: str,
    minimum: int,
    maximum: int,
) -> int:
    value = _required(values, name)

    if not value.isascii() or not value.isdecimal():
        raise ConfigurationError(f"Invalid numeric setting: {name}")

    number = int(value)

    if not minimum <= number <= maximum:
        raise ConfigurationError(f"Numeric setting out of range: {name}")

    return number


def _secret(directory: Path, name: str) -> str:
    path = directory / name

    try:
        content = path.read_bytes()
    except OSError as error:
        raise ConfigurationError(f"Secret unavailable: {name}") from error

    if re.fullmatch(rb"[0-9a-f]{64}", content) is None:
        raise ConfigurationError(f"Invalid secret format: {name}")

    return content.decode("ascii")


def load_settings(
    environ: Mapping[str, str] | None = None,
    secret_dir: Path = Path("/run/secrets"),
) -> Settings:
    """Load and validate environment variables and secret files."""
    values = os.environ if environ is None else environ

    environment = _required(values, "CTC_ENVIRONMENT")
    log_level = _required(values, "CTC_LOG_LEVEL")
    timezone = _required(values, "CTC_TIMEZONE")

    if environment not in {"development", "testing", "production"}:
        raise ConfigurationError("Invalid setting: CTC_ENVIRONMENT")

    if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ConfigurationError("Invalid setting: CTC_LOG_LEVEL")

    if timezone != "UTC":
        raise ConfigurationError("Invalid setting: CTC_TIMEZONE")

    return Settings(
        app_name=_required(values, "CTC_APP_NAME"),
        environment=environment,
        log_level=log_level,
        timezone=timezone,
        engine_port=_number(values, "CTC_ENGINE_PORT", 1, 65535),
        postgres_host=_required(values, "CTC_POSTGRES_HOST"),
        postgres_port=_number(values, "CTC_POSTGRES_PORT", 1, 65535),
        postgres_database=_required(values, "CTC_POSTGRES_DATABASE"),
        postgres_user=_required(values, "CTC_POSTGRES_APP_USER"),
        redis_host=_required(values, "CTC_REDIS_HOST"),
        redis_port=_number(values, "CTC_REDIS_PORT", 1, 65535),
        redis_database=_number(values, "CTC_REDIS_DATABASE", 0, 15),
        postgres_password=_secret(secret_dir, "postgres_app_password"),
        redis_password=_secret(secret_dir, "redis_password"),
        flask_secret_key=_secret(secret_dir, "flask_secret_key"),
    )
