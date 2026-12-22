"""Tests for the user profile REST API endpoints."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import Flask, Request
from flask.testing import FlaskClient
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.models.user import User, UserRole
from ctc_engine.redis_store import get_redis_store
from ctc_engine.routes.users import get_profile_service
from ctc_engine.services.authentication import AuthenticatedUser, AuthenticationService
from ctc_engine.services.profile_service import (
    InvalidCurrentPasswordError,
    ProfileService,
    StoredImage,
    UserNotFoundError,
)
from ctc_engine.services.registration_service import EmailAlreadyRegisteredError

pytestmark = pytest.mark.unit

ME_URL = "/api/users/me"
IMAGE_URL = "/api/users/me/image"
AUTH_HEADER = {"Authorization": "Bearer header.payload.signature"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
CREATED_AT = datetime(2026, 12, 22, 10, 30, tzinfo=UTC)


@pytest.fixture
def identity() -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=uuid4(),
        role=UserRole.ANGLER,
        token_id=uuid4(),
        expires_at=int(datetime.now(UTC).timestamp()) + 600,
    )


@pytest.fixture
def user(identity: AuthenticatedUser) -> User:
    return User(
        id=identity.user_id,
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
        password_hash="hash-that-must-not-leak",
        date_of_birth=date(2000, 5, 17),
        gender="male",
        country="Srbija",
        street="Bulevar",
        street_number="12a",
        profile_image_key=None,
        role="angler",
        created_at=CREATED_AT,
    )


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


@pytest.fixture(autouse=True)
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
def service(monkeypatch: pytest.MonkeyPatch, user: User) -> Mock:
    mock_service = Mock(spec=ProfileService)
    mock_service.get_profile.return_value = user
    mock_service.update_profile.return_value = user
    mock_service.set_image.return_value = user
    mock_service.delete_image.return_value = user

    monkeypatch.setattr(
        "ctc_engine.routes.users.get_profile_service",
        Mock(return_value=mock_service),
    )

    return mock_service


def test_profile_service_factory(app: Flask) -> None:
    with app.app_context():
        assert isinstance(get_profile_service(), ProfileService)


@pytest.mark.parametrize(
    ("method", "url"),
    [("get", ME_URL), ("patch", ME_URL), ("put", IMAGE_URL), ("delete", IMAGE_URL)],
)
def test_profile_requires_authentication(
    client: FlaskClient,
    service: Mock,
    method: str,
    url: str,
) -> None:
    response = getattr(client, method)(url)

    assert response.status_code == 401
    service.get_profile.assert_not_called()


def test_get_profile(
    client: FlaskClient,
    service: Mock,
    identity: AuthenticatedUser,
) -> None:
    response = client.get(ME_URL, headers=AUTH_HEADER)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.get_json()["email"] == "pera@example.com"
    assert b"hash-that-must-not-leak" not in response.data
    service.get_profile.assert_called_once_with(identity.user_id)


def test_update_profile(
    client: FlaskClient,
    service: Mock,
    identity: AuthenticatedUser,
) -> None:
    response = client.patch(ME_URL, headers=AUTH_HEADER, json={"first_name": "Mika"})

    assert response.status_code == 200
    user_id, update = service.update_profile.call_args.args
    assert user_id == identity.user_id
    assert update.changes == {"first_name": "Mika"}


@pytest.mark.parametrize(
    "payload",
    [{}, {"role": "admin"}, {"email": "invalid"}, {"new_password": "NewPassword1"}],
)
def test_invalid_profile_update(
    client: FlaskClient,
    service: Mock,
    payload: dict[str, str],
) -> None:
    response = client.patch(ME_URL, headers=AUTH_HEADER, json=payload)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_input"
    service.update_profile.assert_not_called()


def test_profile_update_too_large(client: FlaskClient, service: Mock) -> None:
    response = client.patch(ME_URL, headers=AUTH_HEADER, json={"street": "a" * 20000})

    assert response.status_code == 413
    service.update_profile.assert_not_called()


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (InvalidCurrentPasswordError(), 403, "invalid_current_password"),
        (EmailAlreadyRegisteredError(), 409, "email_taken"),
        (UserNotFoundError(), 404, "not_found"),
        (SQLAlchemyError(), 503, "service_unavailable"),
    ],
)
def test_profile_update_errors(
    client: FlaskClient,
    service: Mock,
    error: Exception,
    status: int,
    code: str,
) -> None:
    service.update_profile.side_effect = error

    response = client.patch(ME_URL, headers=AUTH_HEADER, json={"first_name": "Mika"})

    assert response.status_code == status
    assert response.get_json()["error"]["code"] == code


@pytest.mark.parametrize(
    ("error", "status"),
    [(UserNotFoundError(), 404), (SQLAlchemyError(), 503)],
)
def test_get_profile_errors(
    client: FlaskClient,
    service: Mock,
    error: Exception,
    status: int,
) -> None:
    service.get_profile.side_effect = error

    assert client.get(ME_URL, headers=AUTH_HEADER).status_code == status


def test_upload_image(
    client: FlaskClient,
    service: Mock,
    identity: AuthenticatedUser,
) -> None:
    response = client.put(
        IMAGE_URL,
        headers={**AUTH_HEADER, "Content-Type": "image/png"},
        data=PNG,
    )

    assert response.status_code == 200
    service.set_image.assert_called_once_with(identity.user_id, "image/png", PNG)


@pytest.mark.parametrize(
    ("content_type", "data"),
    [("image/gif", b"GIF89a"), ("image/png", b"not an image"), ("image/png", b"")],
)
def test_upload_invalid_image(
    client: FlaskClient,
    service: Mock,
    content_type: str,
    data: bytes,
) -> None:
    response = client.put(
        IMAGE_URL,
        headers={**AUTH_HEADER, "Content-Type": content_type},
        data=data,
    )

    assert response.status_code == 415
    assert response.get_json()["error"]["code"] == "invalid_image"
    service.set_image.assert_not_called()


def test_upload_without_content_type(client: FlaskClient, service: Mock) -> None:
    response = client.put(IMAGE_URL, headers=AUTH_HEADER, data=PNG)

    assert response.status_code == 415
    service.set_image.assert_not_called()


def test_upload_too_large_image(client: FlaskClient, service: Mock) -> None:
    response = client.put(
        IMAGE_URL,
        headers={**AUTH_HEADER, "Content-Type": "image/png"},
        data=PNG + b"\x00" * (1024 * 1024),
    )

    assert response.status_code == 413
    service.set_image.assert_not_called()


def test_upload_stream_too_large(
    client: FlaskClient,
    service: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Request, "get_data", Mock(side_effect=RequestEntityTooLarge()))

    response = client.put(
        IMAGE_URL,
        headers={**AUTH_HEADER, "Content-Type": "image/png"},
        data=PNG,
    )

    assert response.status_code == 413
    service.set_image.assert_not_called()


@pytest.mark.parametrize(
    ("error", "status"),
    [(UserNotFoundError(), 404), (SQLAlchemyError(), 503)],
)
def test_upload_image_errors(
    client: FlaskClient,
    service: Mock,
    error: Exception,
    status: int,
) -> None:
    service.set_image.side_effect = error

    response = client.put(
        IMAGE_URL,
        headers={**AUTH_HEADER, "Content-Type": "image/png"},
        data=PNG,
    )

    assert response.status_code == status


def test_delete_image(
    client: FlaskClient,
    service: Mock,
    identity: AuthenticatedUser,
) -> None:
    response = client.delete(IMAGE_URL, headers=AUTH_HEADER)

    assert response.status_code == 200
    service.delete_image.assert_called_once_with(identity.user_id)


@pytest.mark.parametrize(
    ("error", "status"),
    [(UserNotFoundError(), 404), (SQLAlchemyError(), 503)],
)
def test_delete_image_errors(
    client: FlaskClient,
    service: Mock,
    error: Exception,
    status: int,
) -> None:
    service.delete_image.side_effect = error

    assert client.delete(IMAGE_URL, headers=AUTH_HEADER).status_code == status


def test_get_public_image(client: FlaskClient, service: Mock) -> None:
    user_id = uuid4()
    service.get_image.return_value = StoredImage(content_type="image/png", data=PNG)

    response = client.get(f"/api/users/{user_id}/image")

    assert response.status_code == 200
    assert response.data == PNG
    assert response.mimetype == "image/png"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in response.headers["Content-Security-Policy"]
    service.get_image.assert_called_once_with(user_id)


def test_get_missing_image(client: FlaskClient, service: Mock) -> None:
    service.get_image.return_value = None

    assert client.get(f"/api/users/{uuid4()}/image").status_code == 404


def test_get_image_with_invalid_id(client: FlaskClient, service: Mock) -> None:
    assert client.get("/api/users/not-a-uuid/image").status_code == 404
    service.get_image.assert_not_called()


def test_get_image_database_unavailable(client: FlaskClient, service: Mock) -> None:
    service.get_image.side_effect = SQLAlchemyError()

    assert client.get(f"/api/users/{uuid4()}/image").status_code == 503
