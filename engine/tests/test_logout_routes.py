"""Tests for the logout REST API endpoint."""

from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import Flask
from redis.exceptions import RedisError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.models.user import UserRole
from ctc_engine.redis_store import get_redis_store
from ctc_engine.services.authentication import (
    AuthenticatedUser,
    AuthenticationError,
    AuthenticationService,
)

pytestmark = pytest.mark.unit

LOGOUT_URL = "/api/auth/logout"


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
def identity() -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=uuid4(),
        role=UserRole.ANGLER,
        token_id=uuid4(),
        expires_at=int(datetime.now(UTC).timestamp()) + 600,
    )


@pytest.fixture
def authentication_service(
    monkeypatch: pytest.MonkeyPatch,
    identity: AuthenticatedUser,
) -> Mock:
    service = Mock(spec=AuthenticationService)
    service.authenticate.return_value = identity

    monkeypatch.setattr(
        "ctc_engine.auth_middleware.get_authentication_service",
        Mock(return_value=service),
    )

    return service


@pytest.fixture
def revoker(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock_revoker = Mock()

    monkeypatch.setattr(
        "ctc_engine.routes.auth.revoke_access_token",
        mock_revoker,
    )

    return mock_revoker


def test_successful_logout(
    app: Flask,
    authentication_service: Mock,
    revoker: Mock,
    identity: AuthenticatedUser,
) -> None:
    response = app.test_client().post(
        LOGOUT_URL,
        headers={"Authorization": "Bearer example-token"},
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.get_json() == {"message": "Logged out successfully."}

    authentication_service.authenticate.assert_called_once_with("example-token")

    with app.app_context():
        revoker.assert_called_once_with(
            get_redis_store().client,
            identity.token_id,
            identity.expires_at,
        )


def test_logout_without_token(
    app: Flask,
    authentication_service: Mock,
    revoker: Mock,
) -> None:
    response = app.test_client().post(LOGOUT_URL)

    assert response.status_code == 401

    authentication_service.authenticate.assert_not_called()
    revoker.assert_not_called()


def test_logout_with_invalid_token(
    app: Flask,
    authentication_service: Mock,
    revoker: Mock,
) -> None:
    authentication_service.authenticate.side_effect = AuthenticationError()

    response = app.test_client().post(
        LOGOUT_URL,
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401

    revoker.assert_not_called()


def test_logout_when_redis_is_unavailable(
    app: Flask,
    authentication_service: Mock,
    revoker: Mock,
) -> None:
    revoker.side_effect = RedisError()

    response = app.test_client().post(
        LOGOUT_URL,
        headers={"Authorization": "Bearer example-token"},
    )

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "service_unavailable"

    authentication_service.authenticate.assert_called_once_with("example-token")
