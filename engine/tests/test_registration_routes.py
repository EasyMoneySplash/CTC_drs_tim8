from collections.abc import Iterator
from datetime import UTC, date, datetime
from unittest.mock import Mock
from uuid import UUID

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.models.user import User
from ctc_engine.redis_store import get_redis_store
from ctc_engine.routes.users import get_registration_service
from ctc_engine.services.registration_service import (
    EmailAlreadyRegisteredError,
    RegistrationService,
)

pytestmark = pytest.mark.unit

REGISTER_URL = "/api/auth/register"

USER_ID = UUID("6f1c9f5e-3f43-4f3e-9d43-0b7d6f2a1c11")
CREATED_AT = datetime(2026, 12, 22, 10, 30, tzinfo=UTC)


def valid_payload() -> dict[str, str]:
    return {
        "first_name": "Pera",
        "last_name": "Perić",
        "email": " Pera@Example.com ",
        "password": "ExamplePassword123!",
        "date_of_birth": "2000-05-17",
        "gender": "male",
        "country": "Srbija",
        "street": "Bulevar oslobođenja",
        "street_number": "12a",
    }


def registered_user() -> User:
    return User(
        id=USER_ID,
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
        password_hash="hash-that-must-not-leak",
        date_of_birth=date(2000, 5, 17),
        gender="male",
        country="Srbija",
        street="Bulevar oslobođenja",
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
def service(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock_service = Mock(spec=RegistrationService)
    mock_service.register.return_value = registered_user()

    monkeypatch.setattr(
        "ctc_engine.routes.users.get_registration_service",
        Mock(return_value=mock_service),
    )

    return mock_service


def test_registration_service_factory(app: Flask) -> None:
    with app.app_context():
        assert isinstance(get_registration_service(), RegistrationService)


def test_successful_registration(
    client: FlaskClient,
    service: Mock,
) -> None:
    response = client.post(REGISTER_URL, json=valid_payload())

    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"

    assert response.get_json() == {
        "id": str(USER_ID),
        "first_name": "Pera",
        "last_name": "Perić",
        "email": "pera@example.com",
        "date_of_birth": "2000-05-17",
        "gender": "male",
        "country": "Srbija",
        "street": "Bulevar oslobođenja",
        "street_number": "12a",
        "profile_image_key": None,
        "role": "angler",
        "created_at": CREATED_AT.isoformat(),
    }

    data = service.register.call_args.args[0]
    assert data.email == "pera@example.com"


def test_password_hash_is_never_returned(
    client: FlaskClient,
    service: Mock,
) -> None:
    response = client.post(REGISTER_URL, json=valid_payload())

    assert b"hash-that-must-not-leak" not in response.data
    assert b"ExamplePassword123!" not in response.data
    service.register.assert_called_once()


def test_client_cannot_choose_role(
    client: FlaskClient,
    service: Mock,
) -> None:
    payload = valid_payload()
    payload["role"] = "admin"

    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 201
    assert response.get_json()["role"] == "angler"
    assert not hasattr(service.register.call_args.args[0], "role")


@pytest.mark.parametrize(
    "change",
    [
        {"email": "not-an-email"},
        {"password": "short"},
        {"date_of_birth": "2999-01-01"},
        {"gender": "unknown"},
        {"first_name": ""},
        {"street_number": 12},
    ],
)
def test_invalid_payload(
    client: FlaskClient,
    service: Mock,
    change: dict[str, object],
) -> None:
    payload: dict[str, object] = {**valid_payload(), **change}

    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 400
    assert response.get_json() == {
        "error": {
            "code": "invalid_input",
            "message": "Valid registration data is required.",
        }
    }
    service.register.assert_not_called()


def test_missing_json_body(
    client: FlaskClient,
    service: Mock,
) -> None:
    response = client.post(REGISTER_URL, data="not json")

    assert response.status_code == 400
    service.register.assert_not_called()


def test_request_body_too_large(
    client: FlaskClient,
    service: Mock,
) -> None:
    payload = valid_payload()
    payload["street"] = "a" * 20000

    response = client.post(REGISTER_URL, json=payload)

    assert response.status_code == 413
    service.register.assert_not_called()


def test_duplicate_email(
    client: FlaskClient,
    service: Mock,
) -> None:
    service.register.side_effect = EmailAlreadyRegisteredError()

    response = client.post(REGISTER_URL, json=valid_payload())

    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "email_taken"


def test_database_unavailable(
    client: FlaskClient,
    service: Mock,
) -> None:
    service.register.side_effect = SQLAlchemyError("Database unavailable.")

    response = client.post(REGISTER_URL, json=valid_payload())

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "service_unavailable"
