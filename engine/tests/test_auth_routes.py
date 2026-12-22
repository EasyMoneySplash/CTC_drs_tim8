"""Tests for authentication REST API endpoints."""

from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from flask import Flask
from flask.testing import FlaskClient
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.redis_store import get_redis_store
from ctc_engine.routes.auth import get_login_service
from ctc_engine.services.login_service import (
    InvalidCredentialsError,
    LoginBlockedError,
    LoginResult,
    LoginService,
)

pytestmark = pytest.mark.unit

LOGIN_URL = "/api/auth/login"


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
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock_service = Mock(spec=LoginService)

    monkeypatch.setattr(
        "ctc_engine.routes.auth.get_login_service",
        Mock(return_value=mock_service),
    )

    return mock_service


def test_login_service_factory(app: Flask) -> None:
    with app.app_context():
        assert isinstance(get_login_service(), LoginService)


def test_missing_settings(app: Flask) -> None:
    with app.app_context():
        del app.extensions["ctc_settings"]

        with pytest.raises(RuntimeError):
            get_login_service()


def test_successful_login(
    client: FlaskClient,
    service: Mock,
) -> None:
    service.login.return_value = LoginResult(
        access_token="example-token",
        expires_in=3600,
    )

    response = client.post(
        LOGIN_URL,
        json={
            "email": " User@Example.com ",
            "password": "ExamplePassword123!",
        },
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"

    assert response.get_json() == {
        "access_token": "example-token",
        "token_type": "Bearer",
        "expires_in": 3600,
    }

    service.login.assert_called_once_with(
        "user@example.com",
        "ExamplePassword123!",
    )


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"email": 123, "password": "password"},
        {"email": "", "password": "password"},
        {"email": "user@example.com", "password": ""},
        {"email": "a" * 255, "password": "password"},
        {"email": "user@example.com", "password": "a" * 1025},
        {"email": "user\x00@example.com", "password": "password"},
        {"email": "user@example.com", "password": "\ud800"},
    ],
)
def test_invalid_payload(
    client: FlaskClient,
    service: Mock,
    payload: object,
) -> None:
    response = client.post(LOGIN_URL, json=payload)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_input"

    service.login.assert_not_called()


def test_malformed_json(
    client: FlaskClient,
    service: Mock,
) -> None:
    response = client.post(
        LOGIN_URL,
        data="{",
        content_type="application/json",
    )

    assert response.status_code == 400
    service.login.assert_not_called()


def test_oversized_body(
    client: FlaskClient,
    service: Mock,
) -> None:
    response = client.post(
        LOGIN_URL,
        json={
            "email": "user@example.com",
            "password": "a" * 17000,
        },
    )

    assert response.status_code == 413
    service.login.assert_not_called()


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (InvalidCredentialsError(), 401, "invalid_credentials"),
        (LoginBlockedError(), 429, "login_blocked"),
        (SQLAlchemyError(), 503, "service_unavailable"),
        (RedisError(), 503, "service_unavailable"),
    ],
)
def test_login_errors(
    client: FlaskClient,
    service: Mock,
    error: Exception,
    status: int,
    code: str,
) -> None:
    service.login.side_effect = error

    response = client.post(
        LOGIN_URL,
        json={
            "email": "user@example.com",
            "password": "ExamplePassword123!",
        },
    )

    assert response.status_code == status
    assert response.get_json()["error"]["code"] == code
    assert response.headers["Cache-Control"] == "no-store"
