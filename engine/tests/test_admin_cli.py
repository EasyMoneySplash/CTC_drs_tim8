"""Tests for the administrator bootstrap command."""

from collections.abc import Iterator
from datetime import date
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import Flask
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.models.user import User
from ctc_engine.redis_store import get_redis_store
from ctc_engine.services.admin_service import AdminService
from ctc_engine.services.profile_service import UserNotFoundError

pytestmark = pytest.mark.unit


@pytest.fixture
def app(settings: Settings) -> Iterator[Flask]:
    application = create_app(settings)

    try:
        yield application
    finally:
        with application.app_context():
            get_database().dispose()
            get_redis_store().close()


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock_service = Mock(spec=AdminService)
    mock_service.promote_to_admin.return_value = User(
        id=uuid4(),
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
        password_hash="hash",
        date_of_birth=date(2000, 5, 17),
        gender="male",
        country="Srbija",
        street="Bulevar",
        street_number="12a",
        role="admin",
    )

    monkeypatch.setattr("ctc_engine.cli.AdminService", Mock(return_value=mock_service))

    return mock_service


def test_promote_admin(app: Flask, service: Mock) -> None:
    result = app.test_cli_runner().invoke(args=["promote-admin", " Pera@Example.com "])

    assert result.exit_code == 0
    assert "pera@example.com is now an administrator" in result.output
    service.promote_to_admin.assert_called_once_with("pera@example.com")


def test_promote_admin_with_invalid_email(app: Flask, service: Mock) -> None:
    result = app.test_cli_runner().invoke(args=["promote-admin", "not-an-email"])

    assert result.exit_code == 1
    assert "valid email address" in result.output
    service.promote_to_admin.assert_not_called()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (UserNotFoundError(), "No account is registered"),
        (SQLAlchemyError(), "temporarily unavailable"),
    ],
)
def test_promote_admin_errors(
    app: Flask,
    service: Mock,
    error: Exception,
    message: str,
) -> None:
    service.promote_to_admin.side_effect = error

    result = app.test_cli_runner().invoke(args=["promote-admin", "pera@example.com"])

    assert result.exit_code == 1
    assert message in result.output
