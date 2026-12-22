"""Tests for shared Flask authentication middleware."""

from collections.abc import Iterator
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import Flask, Response, jsonify
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.auth_middleware import (
    get_authenticated_user,
    get_authentication_service,
    require_auth,
)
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

PROTECTED_URL = "/api/test/protected/123"


@pytest.fixture
def app(settings: Settings) -> Iterator[Flask]:
    application = create_app(settings)

    @application.get("/api/test/protected/<item_id>")
    @require_auth
    def protected(item_id: str) -> Response:
        identity = get_authenticated_user()

        return jsonify(
            item_id=item_id,
            user_id=str(identity.user_id),
            role=identity.role.value,
        )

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
        expires_at=2000000000,
    )


@pytest.fixture
def service(
    monkeypatch: pytest.MonkeyPatch,
    identity: AuthenticatedUser,
) -> Mock:
    mock_service = Mock(spec=AuthenticationService)
    mock_service.authenticate.return_value = identity

    monkeypatch.setattr(
        "ctc_engine.auth_middleware.get_authentication_service",
        Mock(return_value=mock_service),
    )

    return mock_service


def test_service_factory(app: Flask) -> None:
    with app.app_context():
        assert isinstance(
            get_authentication_service(),
            AuthenticationService,
        )


def test_missing_settings(app: Flask) -> None:
    with app.app_context():
        del app.extensions["ctc_settings"]

        with pytest.raises(RuntimeError):
            get_authentication_service()


def test_missing_identity(app: Flask) -> None:
    with app.test_request_context(), pytest.raises(RuntimeError):
        get_authenticated_user()


def test_protected_route(
    app: Flask,
    service: Mock,
    identity: AuthenticatedUser,
) -> None:
    response = app.test_client().get(
        PROTECTED_URL,
        headers={"Authorization": "Bearer example-token"},
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "item_id": "123",
        "user_id": str(identity.user_id),
        "role": "angler",
    }

    service.authenticate.assert_called_once_with("example-token")


@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "Basic example-token",
        "Bearer",
        "Bearer first second",
        "Bearer " + "a" * 4097,
    ],
)
def test_invalid_authorization_header(
    app: Flask,
    service: Mock,
    header: str | None,
) -> None:
    headers = {} if header is None else {"Authorization": header}

    response = app.test_client().get(
        PROTECTED_URL,
        headers=headers,
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == 'Bearer realm="ctc"'

    service.authenticate.assert_not_called()


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AuthenticationError(), 401, "unauthorized"),
        (RedisError(), 503, "service_unavailable"),
        (SQLAlchemyError(), 503, "service_unavailable"),
    ],
)
def test_authentication_errors(
    app: Flask,
    service: Mock,
    error: Exception,
    status: int,
    code: str,
) -> None:
    service.authenticate.side_effect = error

    response = app.test_client().get(
        PROTECTED_URL,
        headers={"Authorization": "Bearer example-token"},
    )

    assert response.status_code == status
    assert response.get_json()["error"]["code"] == code
