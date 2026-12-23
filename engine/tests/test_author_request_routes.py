"""Tests for the author role request REST API endpoints."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.config import Settings, SmtpSettings
from ctc_engine.database import get_database
from ctc_engine.models.author_request import AuthorRequestStatus
from ctc_engine.models.user import UserRole
from ctc_engine.redis_store import get_redis_store
from ctc_engine.routes.admin import get_author_request_service as admin_service_factory
from ctc_engine.routes.admin import get_email_notifier
from ctc_engine.routes.users import get_author_request_service as user_service_factory
from ctc_engine.services.authentication import AuthenticatedUser, AuthenticationService
from ctc_engine.services.author_request_service import (
    AuthorRequestAlreadyDecidedError,
    AuthorRequestNotAllowedError,
    AuthorRequestNotFoundError,
    AuthorRequestPendingError,
    AuthorRequestService,
    AuthorRequestView,
)
from ctc_engine.services.author_request_validation import AuthorRequestDecision, Decision
from ctc_engine.services.email_notifications import EmailNotifier
from ctc_engine.services.profile_service import UserNotFoundError

pytestmark = pytest.mark.unit

MY_URL = "/api/users/me/author-requests"
ADMIN_URL = "/api/admin/author-requests"
AUTH_HEADER = {"Authorization": "Bearer header.payload.signature"}
NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


def make_identity(role: UserRole) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=uuid4(),
        role=role,
        token_id=uuid4(),
        expires_at=int(datetime.now(UTC).timestamp()) + 600,
    )


def make_view(status: str = "pending", reason: str | None = None) -> AuthorRequestView:
    return AuthorRequestView(
        id=uuid4(),
        status=status,
        rejection_reason=reason,
        created_at=NOW,
        decided_at=None if status == "pending" else NOW,
        user_id=uuid4(),
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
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
    return make_identity(UserRole.ANGLER)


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
def service(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock_service = Mock(spec=AuthorRequestService)
    mock_service.create_request.return_value = make_view()
    mock_service.latest_for_user.return_value = make_view("rejected", "Razlog")
    mock_service.list_requests.return_value = [make_view()]
    mock_service.decide.return_value = make_view("approved")

    factory = Mock(return_value=mock_service)
    monkeypatch.setattr("ctc_engine.routes.users.get_author_request_service", factory)
    monkeypatch.setattr("ctc_engine.routes.admin.get_author_request_service", factory)

    return mock_service


@pytest.fixture
def notifier(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mock_notifier = Mock(spec=EmailNotifier)

    monkeypatch.setattr(
        "ctc_engine.routes.admin.get_email_notifier",
        Mock(return_value=mock_notifier),
    )

    return mock_notifier


@pytest.fixture
def as_admin(authentication_service: Mock) -> AuthenticatedUser:
    admin = make_identity(UserRole.ADMIN)
    authentication_service.authenticate.return_value = admin
    return admin


def test_service_factories(app: Flask) -> None:
    with app.app_context():
        assert isinstance(user_service_factory(), AuthorRequestService)
        assert isinstance(admin_service_factory(), AuthorRequestService)
        assert isinstance(get_email_notifier(), EmailNotifier)


def test_email_notifier_uses_smtp_settings(app: Flask, settings: Settings) -> None:
    smtp = SmtpSettings(host="smtp.example.com", port=587, security="starttls", sender="a@b.com")
    app.extensions["ctc_settings"] = replace(settings, smtp=smtp)

    with app.app_context():
        assert get_email_notifier()._settings == smtp


def test_email_notifier_requires_settings(app: Flask) -> None:
    app.extensions["ctc_settings"] = object()

    with app.app_context(), pytest.raises(RuntimeError):
        get_email_notifier()


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("get", MY_URL),
        ("post", MY_URL),
        ("get", ADMIN_URL),
        ("patch", f"{ADMIN_URL}/{uuid4()}"),
    ],
)
def test_requires_authentication(
    client: FlaskClient,
    service: Mock,
    method: str,
    url: str,
) -> None:
    assert getattr(client, method)(url).status_code == 401
    assert service.mock_calls == []


def test_create_request(client: FlaskClient, service: Mock, identity: AuthenticatedUser) -> None:
    response = client.post(MY_URL, headers=AUTH_HEADER)

    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"
    body = response.get_json()
    assert body["status"] == "pending"
    assert body["user"]["email"] == "pera@example.com"
    service.create_request.assert_called_once_with(identity.user_id)


def test_create_request_ignores_body(client: FlaskClient, service: Mock) -> None:
    response = client.post(MY_URL, headers=AUTH_HEADER, json={"role": "admin", "user_id": "x"})

    assert response.status_code == 201
    service.create_request.assert_called_once()


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AuthorRequestPendingError(), 409, "author_request_pending"),
        (AuthorRequestNotAllowedError(), 409, "already_author"),
        (UserNotFoundError(), 404, "not_found"),
        (SQLAlchemyError(), 503, "service_unavailable"),
    ],
)
def test_create_request_errors(
    client: FlaskClient,
    service: Mock,
    error: Exception,
    status: int,
    code: str,
) -> None:
    service.create_request.side_effect = error

    response = client.post(MY_URL, headers=AUTH_HEADER)

    assert response.status_code == status
    assert response.get_json()["error"]["code"] == code


def test_get_my_latest_request(
    client: FlaskClient,
    service: Mock,
    identity: AuthenticatedUser,
) -> None:
    response = client.get(MY_URL, headers=AUTH_HEADER)

    assert response.status_code == 200
    assert response.get_json()["request"]["rejection_reason"] == "Razlog"
    service.latest_for_user.assert_called_once_with(identity.user_id)


def test_get_my_request_when_none(client: FlaskClient, service: Mock) -> None:
    service.latest_for_user.return_value = None

    response = client.get(MY_URL, headers=AUTH_HEADER)

    assert response.get_json() == {"request": None}


def test_get_my_request_database_unavailable(client: FlaskClient, service: Mock) -> None:
    service.latest_for_user.side_effect = SQLAlchemyError()

    assert client.get(MY_URL, headers=AUTH_HEADER).status_code == 503


@pytest.mark.parametrize("role", [UserRole.ANGLER, UserRole.AUTHOR])
@pytest.mark.parametrize(
    ("method", "url"),
    [("get", ADMIN_URL), ("patch", f"{ADMIN_URL}/{uuid4()}")],
)
def test_admin_endpoints_require_admin(
    client: FlaskClient,
    service: Mock,
    notifier: Mock,
    authentication_service: Mock,
    role: UserRole,
    method: str,
    url: str,
) -> None:
    authentication_service.authenticate.return_value = make_identity(role)

    response = getattr(client, method)(url, headers=AUTH_HEADER, json={"decision": "approve"})

    assert response.status_code == 403
    service.list_requests.assert_not_called()
    service.decide.assert_not_called()
    notifier.send.assert_not_called()


@pytest.mark.usefixtures("as_admin")
def test_list_requests(client: FlaskClient, service: Mock) -> None:
    response = client.get(ADMIN_URL, headers=AUTH_HEADER)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.get_json()["requests"][0]["status"] == "pending"
    service.list_requests.assert_called_once_with(None)


@pytest.mark.usefixtures("as_admin")
def test_list_requests_by_status(client: FlaskClient, service: Mock) -> None:
    assert client.get(f"{ADMIN_URL}?status=pending", headers=AUTH_HEADER).status_code == 200
    service.list_requests.assert_called_once_with(AuthorRequestStatus.PENDING)


@pytest.mark.usefixtures("as_admin")
def test_list_requests_with_invalid_status(client: FlaskClient, service: Mock) -> None:
    response = client.get(f"{ADMIN_URL}?status=everything", headers=AUTH_HEADER)

    assert response.status_code == 400
    service.list_requests.assert_not_called()


@pytest.mark.usefixtures("as_admin")
def test_list_requests_database_unavailable(client: FlaskClient, service: Mock) -> None:
    service.list_requests.side_effect = SQLAlchemyError()

    assert client.get(ADMIN_URL, headers=AUTH_HEADER).status_code == 503


def test_approve_request(
    client: FlaskClient,
    service: Mock,
    notifier: Mock,
    as_admin: AuthenticatedUser,
) -> None:
    request_id = uuid4()

    response = client.patch(
        f"{ADMIN_URL}/{request_id}",
        headers=AUTH_HEADER,
        json={"decision": "approve"},
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "approved"
    service.decide.assert_called_once_with(
        request_id,
        as_admin.user_id,
        AuthorRequestDecision(Decision.APPROVE),
    )

    email = notifier.send.call_args.args[0]

    assert email.recipient == "pera@example.com"
    assert "odobren" in email.subject


@pytest.mark.usefixtures("as_admin")
def test_reject_request_sends_reason(
    client: FlaskClient,
    service: Mock,
    notifier: Mock,
) -> None:
    service.decide.return_value = make_view("rejected", "Nedostaju podaci.")

    response = client.patch(
        f"{ADMIN_URL}/{uuid4()}",
        headers=AUTH_HEADER,
        json={"decision": "reject", "reason": "Nedostaju podaci."},
    )

    assert response.status_code == 200
    assert response.get_json()["rejection_reason"] == "Nedostaju podaci."
    assert "Nedostaju podaci." in notifier.send.call_args.args[0].body


@pytest.mark.usefixtures("as_admin")
@pytest.mark.parametrize(
    "payload",
    [{}, {"decision": "reject"}, {"decision": "reject", "reason": " "}, {"decision": "x"}],
)
def test_invalid_decision(
    client: FlaskClient,
    service: Mock,
    notifier: Mock,
    payload: dict[str, str],
) -> None:
    response = client.patch(f"{ADMIN_URL}/{uuid4()}", headers=AUTH_HEADER, json=payload)

    assert response.status_code == 400
    service.decide.assert_not_called()
    notifier.send.assert_not_called()


@pytest.mark.usefixtures("as_admin")
def test_decision_body_too_large(client: FlaskClient, service: Mock) -> None:
    response = client.patch(
        f"{ADMIN_URL}/{uuid4()}",
        headers=AUTH_HEADER,
        json={"decision": "reject", "reason": "a" * 10000},
    )

    assert response.status_code == 413
    service.decide.assert_not_called()


@pytest.mark.usefixtures("as_admin")
@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AuthorRequestNotFoundError(), 404, "not_found"),
        (UserNotFoundError(), 404, "not_found"),
        (AuthorRequestAlreadyDecidedError(), 409, "already_decided"),
        (SQLAlchemyError(), 503, "service_unavailable"),
    ],
)
def test_decision_errors_do_not_send_email(
    client: FlaskClient,
    service: Mock,
    notifier: Mock,
    error: Exception,
    status: int,
    code: str,
) -> None:
    service.decide.side_effect = error

    response = client.patch(
        f"{ADMIN_URL}/{uuid4()}",
        headers=AUTH_HEADER,
        json={"decision": "approve"},
    )

    assert response.status_code == status
    assert response.get_json()["error"]["code"] == code
    notifier.send.assert_not_called()


@pytest.mark.usefixtures("as_admin")
def test_decision_succeeds_when_email_cannot_start(
    client: FlaskClient,
    service: Mock,
    notifier: Mock,
) -> None:
    notifier.send.side_effect = OSError("Cannot start process.")

    response = client.patch(
        f"{ADMIN_URL}/{uuid4()}",
        headers=AUTH_HEADER,
        json={"decision": "approve"},
    )

    assert response.status_code == 200
    service.decide.assert_called_once()


@pytest.mark.usefixtures("as_admin", "service")
def test_decision_with_invalid_id(client: FlaskClient) -> None:
    response = client.patch(f"{ADMIN_URL}/not-a-uuid", headers=AUTH_HEADER, json={})

    assert response.status_code == 404
