"""Tests for the administrator REST API endpoints."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.models.user import User, UserRole
from ctc_engine.redis_store import get_redis_store
from ctc_engine.routes.admin import get_admin_service
from ctc_engine.services.admin_service import AdminAccountProtectedError, AdminService
from ctc_engine.services.authentication import AuthenticatedUser, AuthenticationService
from ctc_engine.services.profile_service import UserNotFoundError

pytestmark = pytest.mark.unit

USERS_URL = "/api/admin/users"
AUTH_HEADER = {"Authorization": "Bearer header.payload.signature"}
CREATED_AT = datetime(2026, 12, 22, 10, 30, tzinfo=UTC)


def make_identity(role: UserRole) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=uuid4(),
        role=role,
        token_id=uuid4(),
        expires_at=int(datetime.now(UTC).timestamp()) + 600,
    )


@pytest.fixture
def user() -> User:
    return User(
        id=uuid4(),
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


@pytest.fixture
def identity() -> AuthenticatedUser:
    return make_identity(UserRole.ADMIN)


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
    mock_service = Mock(spec=AdminService)
    mock_service.list_users.return_value = [user]

    monkeypatch.setattr(
        "ctc_engine.routes.admin.get_admin_service",
        Mock(return_value=mock_service),
    )

    return mock_service


def test_admin_service_factory(app: Flask) -> None:
    with app.app_context():
        assert isinstance(get_admin_service(), AdminService)


@pytest.mark.parametrize(
    ("method", "url"),
    [("get", USERS_URL), ("delete", f"{USERS_URL}/{uuid4()}")],
)
def test_admin_requires_authentication(
    client: FlaskClient,
    service: Mock,
    method: str,
    url: str,
) -> None:
    response = getattr(client, method)(url)

    assert response.status_code == 401
    service.list_users.assert_not_called()
    service.delete_user.assert_not_called()


@pytest.mark.parametrize("role", [UserRole.ANGLER, UserRole.AUTHOR])
@pytest.mark.parametrize(
    ("method", "url"),
    [("get", USERS_URL), ("delete", f"{USERS_URL}/{uuid4()}")],
)
def test_admin_requires_admin_role(
    client: FlaskClient,
    service: Mock,
    authentication_service: Mock,
    role: UserRole,
    method: str,
    url: str,
) -> None:
    authentication_service.authenticate.return_value = make_identity(role)

    response = getattr(client, method)(url, headers=AUTH_HEADER)

    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "forbidden"
    service.list_users.assert_not_called()
    service.delete_user.assert_not_called()


def test_list_users(client: FlaskClient, service: Mock, user: User) -> None:
    response = client.get(USERS_URL, headers=AUTH_HEADER)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.get_json()["users"][0]["id"] == str(user.id)
    assert b"hash-that-must-not-leak" not in response.data
    service.list_users.assert_called_once_with()


def test_list_users_database_unavailable(client: FlaskClient, service: Mock) -> None:
    service.list_users.side_effect = SQLAlchemyError()

    response = client.get(USERS_URL, headers=AUTH_HEADER)

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "service_unavailable"


def test_delete_user(client: FlaskClient, service: Mock) -> None:
    user_id = uuid4()

    response = client.delete(f"{USERS_URL}/{user_id}", headers=AUTH_HEADER)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.get_json() == {"message": "User deleted successfully."}
    service.delete_user.assert_called_once_with(user_id)


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (UserNotFoundError(), 404, "not_found"),
        (AdminAccountProtectedError(), 409, "admin_protected"),
        (IntegrityError("DELETE", {}, Exception("fk")), 409, "user_in_use"),
        (SQLAlchemyError(), 503, "service_unavailable"),
    ],
)
def test_delete_user_errors(
    client: FlaskClient,
    service: Mock,
    error: Exception,
    status: int,
    code: str,
) -> None:
    service.delete_user.side_effect = error

    response = client.delete(f"{USERS_URL}/{uuid4()}", headers=AUTH_HEADER)

    assert response.status_code == status
    assert response.get_json()["error"]["code"] == code


def test_delete_user_with_invalid_id(client: FlaskClient, service: Mock) -> None:
    assert client.delete(f"{USERS_URL}/not-a-uuid", headers=AUTH_HEADER).status_code == 404
    service.delete_user.assert_not_called()
