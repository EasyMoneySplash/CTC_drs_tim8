"""Tests for the optional SMTP configuration."""

from pathlib import Path

import pytest

from ctc_engine.config import ConfigurationError, SmtpSettings, load_settings, load_smtp_settings

pytestmark = pytest.mark.unit

SMTP_ENVIRONMENT = {
    "CTC_SMTP_HOST": "smtp.example.com",
    "CTC_SMTP_PORT": "587",
    "CTC_SMTP_SECURITY": "starttls",
    "CTC_SMTP_SENDER": "noreply@example.com",
    "CTC_SMTP_USERNAME": "mailer",
}


@pytest.fixture
def smtp_secret_dir(secret_dir: Path) -> Path:
    (secret_dir / "smtp_password").write_bytes(b"App Password 123!\n")
    return secret_dir


def test_smtp_is_disabled_without_host(environment: dict[str, str], secret_dir: Path) -> None:
    assert load_settings(environment, secret_dir).smtp is None
    assert load_smtp_settings({"CTC_SMTP_HOST": ""}, secret_dir) is None


def test_smtp_settings(environment: dict[str, str], smtp_secret_dir: Path) -> None:
    settings = load_settings({**environment, **SMTP_ENVIRONMENT}, smtp_secret_dir)

    assert settings.smtp == SmtpSettings(
        host="smtp.example.com",
        port=587,
        security="starttls",
        sender="noreply@example.com",
        username="mailer",
        password="App Password 123!",
    )
    assert "App Password" not in repr(settings)


def test_smtp_without_credentials(secret_dir: Path) -> None:
    values = {**SMTP_ENVIRONMENT, "CTC_SMTP_SECURITY": "none", "CTC_SMTP_PORT": "25"}
    del values["CTC_SMTP_USERNAME"]

    smtp = load_smtp_settings(values, secret_dir)

    assert smtp is not None
    assert smtp.username is None
    assert smtp.password is None


def test_password_is_ignored_without_username(smtp_secret_dir: Path) -> None:
    values = {key: value for key, value in SMTP_ENVIRONMENT.items() if key != "CTC_SMTP_USERNAME"}

    smtp = load_smtp_settings(values, smtp_secret_dir)

    assert smtp is not None
    assert smtp.password is None


def test_empty_password_file_means_no_password(secret_dir: Path) -> None:
    (secret_dir / "smtp_password").write_bytes(b"")

    with pytest.raises(ConfigurationError, match="smtp_password"):
        load_smtp_settings(SMTP_ENVIRONMENT, secret_dir)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CTC_SMTP_HOST", " smtp.example.com"),
        ("CTC_SMTP_PORT", "0"),
        ("CTC_SMTP_PORT", "smtp"),
        ("CTC_SMTP_SECURITY", "tls"),
        ("CTC_SMTP_SECURITY", None),
        ("CTC_SMTP_SENDER", "noreply"),
        ("CTC_SMTP_SENDER", "no reply@example.com"),
        ("CTC_SMTP_SENDER", None),
    ],
)
def test_invalid_smtp_setting(smtp_secret_dir: Path, name: str, value: str | None) -> None:
    values = dict(SMTP_ENVIRONMENT)

    if value is None:
        del values[name]
    else:
        values[name] = value

    with pytest.raises(ConfigurationError):
        load_smtp_settings(values, smtp_secret_dir)


def test_credentials_require_encryption(smtp_secret_dir: Path) -> None:
    with pytest.raises(ConfigurationError, match="encrypted"):
        load_smtp_settings({**SMTP_ENVIRONMENT, "CTC_SMTP_SECURITY": "none"}, smtp_secret_dir)


def test_missing_password_secret(secret_dir: Path) -> None:
    with pytest.raises(ConfigurationError, match="smtp_password"):
        load_smtp_settings(SMTP_ENVIRONMENT, secret_dir)


@pytest.mark.parametrize(
    "content",
    [b"\xff\xfe", b"line\nbreak", b"tab\tpassword", b"a" * 1025],
)
def test_invalid_password_secret(secret_dir: Path, content: bytes) -> None:
    (secret_dir / "smtp_password").write_bytes(content)

    with pytest.raises(ConfigurationError, match="smtp_password"):
        load_smtp_settings(SMTP_ENVIRONMENT, secret_dir)


def test_unreadable_password_secret(secret_dir: Path) -> None:
    (secret_dir / "smtp_password").mkdir()

    with pytest.raises(ConfigurationError, match="Secret unavailable"):
        load_smtp_settings(SMTP_ENVIRONMENT, secret_dir)
