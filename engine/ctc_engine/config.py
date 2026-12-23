"""Centralized Engine configuration."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


class ConfigurationError(RuntimeError):
    """Raised when required application configuration is invalid."""


SMTP_SECURITY_MODES = frozenset({"starttls", "ssl", "none"})
MAX_SMTP_PASSWORD_LENGTH = 1024


@dataclass(frozen=True, slots=True)
class SmtpSettings:
    """Optional outgoing email configuration."""

    host: str
    port: int
    security: str
    sender: str
    username: str | None = None
    password: str | None = field(default=None, repr=False)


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
    smtp: SmtpSettings | None = None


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


def _optional(values: Mapping[str, str], name: str) -> str | None:
    value = values.get(name)

    if value is None or value == "":
        return None

    if not value.strip() or value != value.strip():
        raise ConfigurationError(f"Invalid setting: {name}")

    return value


def _optional_text_secret(directory: Path, name: str) -> str | None:
    path = directory / name

    try:
        content = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ConfigurationError(f"Secret unavailable: {name}") from error

    content = content.removesuffix(b"\n").removesuffix(b"\r")

    try:
        value = content.decode("utf-8")
    except UnicodeDecodeError:
        raise ConfigurationError(f"Invalid secret format: {name}") from None

    if len(value) > MAX_SMTP_PASSWORD_LENGTH or any(
        not character.isprintable() for character in value
    ):
        raise ConfigurationError(f"Invalid secret format: {name}")

    return value or None


def load_smtp_settings(values: Mapping[str, str], secret_dir: Path) -> SmtpSettings | None:
    """Load optional SMTP settings; without a host, email runs in log-only mode."""
    host = _optional(values, "CTC_SMTP_HOST")

    if host is None:
        return None

    security = _required(values, "CTC_SMTP_SECURITY")
    sender = _required(values, "CTC_SMTP_SENDER")
    username = _optional(values, "CTC_SMTP_USERNAME")
    password = _optional_text_secret(secret_dir, "smtp_password")

    if security not in SMTP_SECURITY_MODES:
        raise ConfigurationError("Invalid setting: CTC_SMTP_SECURITY")

    local, separator, domain = sender.partition("@")

    if not local or not separator or "." not in domain or any(c.isspace() for c in sender):
        raise ConfigurationError("Invalid setting: CTC_SMTP_SENDER")

    if username is not None and password is None:
        raise ConfigurationError("Missing secret: smtp_password")

    if username is not None and security == "none":
        raise ConfigurationError("SMTP credentials require an encrypted connection.")

    return SmtpSettings(
        host=host,
        port=_number(values, "CTC_SMTP_PORT", 1, 65535),
        security=security,
        sender=sender,
        username=username,
        password=password if username is not None else None,
    )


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
        smtp=load_smtp_settings(values, secret_dir),
    )
