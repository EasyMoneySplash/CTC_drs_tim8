"""Tests for the administrator WebSocket feed of pending author requests."""

import contextlib
import json
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import Flask
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.models.author_request import AuthorRequestStatus
from ctc_engine.models.user import UserRole
from ctc_engine.redis_store import get_redis_store
from ctc_engine.routes import author_request_socket as feed
from ctc_engine.services.authentication import (
    AuthenticatedUser,
    AuthenticationError,
    AuthenticationService,
)
from ctc_engine.services.author_request_service import AuthorRequestService, AuthorRequestView

pytestmark = pytest.mark.unit

TOKEN = "header.payload.signature"
AUTH_MESSAGE = json.dumps({"type": "auth", "token": TOKEN})
NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


class ClientDisconnectedError(Exception):
    """Simulates the client closing the connection."""


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeWebSocket:
    """Replays client messages; None means the receive timeout elapsed."""

    def __init__(self, clock: FakeClock, messages: list[str | bytes | None]) -> None:
        self.clock = clock
        self.messages = messages
        self.sent: list[dict[str, object]] = []
        self.closed: tuple[int | None, str | None] | None = None
        self.timeouts: list[float | None] = []

    def send(self, data: str) -> None:
        self.sent.append(json.loads(data))

    def receive(self, timeout: float | None = None) -> str | bytes | None:
        self.timeouts.append(timeout)

        if not self.messages:
            raise ClientDisconnectedError

        message = self.messages.pop(0)

        if message is None and timeout is not None:
            self.clock.now += timeout

        return message

    def close(self, reason: int | None = None, message: str | None = None) -> None:
        self.closed = (reason, message)


def make_identity(role: UserRole) -> AuthenticatedUser:
    return AuthenticatedUser(user_id=uuid4(), role=role, token_id=uuid4(), expires_at=0)


def make_view(email: str) -> AuthorRequestView:
    return AuthorRequestView(
        id=uuid4(),
        status="pending",
        rejection_reason=None,
        created_at=NOW,
        decided_at=None,
        user_id=uuid4(),
        first_name="Pera",
        last_name="Perić",
        email=email,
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
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake = FakeClock()
    monkeypatch.setattr(feed, "monotonic", fake)
    return fake


@pytest.fixture
def authentication(monkeypatch: pytest.MonkeyPatch) -> Mock:
    service = Mock(spec=AuthenticationService)
    service.authenticate.return_value = make_identity(UserRole.ADMIN)
    monkeypatch.setattr(feed, "get_authentication_service", Mock(return_value=service))
    return service


@pytest.fixture
def requests(monkeypatch: pytest.MonkeyPatch) -> Mock:
    service = Mock(spec=AuthorRequestService)
    service.list_requests.return_value = [make_view("pera@example.com")]
    monkeypatch.setattr(feed, "get_author_request_service", Mock(return_value=service))
    return service


def run_feed(
    app: Flask,
    ws: feed.WebSocketConnection,
    headers: dict[str, str] | None = None,
) -> None:
    with (
        app.test_request_context(
            feed.LIVE_AUTHOR_REQUESTS_PATH,
            headers=headers or {"Host": "127.0.0.1"},
        ),
        contextlib.suppress(ClientDisconnectedError),
    ):
        feed.author_request_feed(ws)


def test_route_is_registered_with_heartbeat(app: Flask) -> None:
    rules = [
        rule for rule in app.url_map.iter_rules() if rule.rule == feed.LIVE_AUTHOR_REQUESTS_PATH
    ]

    assert len(rules) == 1
    assert rules[0].websocket is True
    assert app.config["SOCK_SERVER_OPTIONS"] == {
        "ping_interval": 25,
        "max_message_size": 4096,
        "cors_allowed_origins": "*",
    }


@pytest.mark.parametrize(
    ("origin", "host", "expected"),
    [
        (None, "127.0.0.1", True),
        ("http://127.0.0.1:8080", "127.0.0.1", True),
        ("http://127.0.0.1:5173", "127.0.0.1:8080", True),
        ("https://ctc.example.com", "ctc.example.com", True),
        ("https://evil.example.com", "ctc.example.com", False),
        ("null", "127.0.0.1", False),
    ],
)
def test_origin_allowed(origin: str | None, host: str, expected: bool) -> None:
    assert feed.origin_allowed(origin, host) is expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (AUTH_MESSAGE, TOKEN),
        (None, None),
        (b"binary", None),
        ("not json", None),
        ("[]", None),
        (json.dumps({"type": "hello", "token": TOKEN}), None),
        (json.dumps({"type": "auth"}), None),
        (json.dumps({"type": "auth", "token": ""}), None),
        (json.dumps({"type": "auth", "token": 5}), None),
        (json.dumps({"type": "auth", "token": "a" * 5000}), None),
    ],
)
def test_read_auth_token(message: str | bytes | None, expected: str | None) -> None:
    assert feed.read_auth_token(message) == expected


@pytest.mark.usefixtures("authentication", "requests")
def test_cross_site_origin_is_rejected(app: Flask, clock: FakeClock) -> None:
    ws = FakeWebSocket(clock, [AUTH_MESSAGE])

    run_feed(app, ws, {"Host": "127.0.0.1", "Origin": "https://evil.example.com"})

    assert ws.closed == (feed.CLOSE_FORBIDDEN, "Origin is not allowed.")
    assert ws.sent == []


@pytest.mark.parametrize("message", [None, "not json", json.dumps({"type": "auth"})])
def test_missing_authentication(
    app: Flask,
    clock: FakeClock,
    authentication: Mock,
    message: str | None,
) -> None:
    ws = FakeWebSocket(clock, [message])

    run_feed(app, ws)

    assert ws.closed is not None
    assert ws.closed[0] == feed.CLOSE_UNAUTHORIZED
    assert ws.timeouts[0] == feed.AUTH_TIMEOUT_SECONDS
    authentication.authenticate.assert_not_called()


@pytest.mark.usefixtures("requests")
@pytest.mark.parametrize(
    ("error", "code"),
    [
        (AuthenticationError("expired"), feed.CLOSE_UNAUTHORIZED),
        (RedisError(), feed.CLOSE_INTERNAL_ERROR),
        (SQLAlchemyError(), feed.CLOSE_INTERNAL_ERROR),
    ],
)
def test_authentication_failures(
    app: Flask,
    clock: FakeClock,
    authentication: Mock,
    error: Exception,
    code: int,
) -> None:
    authentication.authenticate.side_effect = error
    ws = FakeWebSocket(clock, [AUTH_MESSAGE])

    run_feed(app, ws)

    assert ws.closed is not None
    assert ws.closed[0] == code
    assert ws.sent == []


@pytest.mark.parametrize("role", [UserRole.ANGLER, UserRole.AUTHOR])
def test_non_admin_is_rejected(
    app: Flask,
    clock: FakeClock,
    authentication: Mock,
    requests: Mock,
    role: UserRole,
) -> None:
    authentication.authenticate.return_value = make_identity(role)
    ws = FakeWebSocket(clock, [AUTH_MESSAGE])

    run_feed(app, ws)

    assert ws.closed == (feed.CLOSE_FORBIDDEN, "Administrator role is required.")
    requests.list_requests.assert_not_called()


def test_admin_receives_pending_requests_and_changes(
    app: Flask,
    clock: FakeClock,
    authentication: Mock,
    requests: Mock,
) -> None:
    first = [make_view("pera@example.com")]
    second = [*first, make_view("mika@example.com")]
    requests.list_requests.side_effect = [first, first, second]
    ws = FakeWebSocket(clock, [AUTH_MESSAGE, None, None])

    run_feed(app, ws)

    assert [len(message["requests"]) for message in ws.sent] == [1, 2]  # type: ignore[arg-type]
    assert ws.sent[0]["type"] == "author_requests"
    requests.list_requests.assert_called_with(AuthorRequestStatus.PENDING)
    authentication.authenticate.assert_called_with(TOKEN)
    assert authentication.authenticate.call_count == 3
    assert ws.timeouts[1:] == [feed.POLL_INTERVAL_SECONDS] * 3


def test_revoked_token_closes_open_feed(
    app: Flask,
    clock: FakeClock,
    authentication: Mock,
    requests: Mock,
) -> None:
    authentication.authenticate.side_effect = [
        make_identity(UserRole.ADMIN),
        AuthenticationError("Access token is revoked."),
    ]
    ws = FakeWebSocket(clock, [AUTH_MESSAGE, None, None])

    run_feed(app, ws)

    assert len(ws.sent) == 1
    assert ws.closed is not None
    assert ws.closed[0] == feed.CLOSE_UNAUTHORIZED
    assert requests.list_requests.call_count == 1


def test_demoted_admin_is_disconnected(
    app: Flask,
    clock: FakeClock,
    authentication: Mock,
) -> None:
    authentication.authenticate.side_effect = [
        make_identity(UserRole.ADMIN),
        make_identity(UserRole.ANGLER),
    ]
    ws = FakeWebSocket(clock, [AUTH_MESSAGE, None])

    with pytest.MonkeyPatch.context() as patch:
        service = Mock(spec=AuthorRequestService, **{"list_requests.return_value": []})
        patch.setattr(feed, "get_author_request_service", Mock(return_value=service))
        run_feed(app, ws)

    assert ws.closed == (feed.CLOSE_FORBIDDEN, "Administrator role is required.")


@pytest.mark.usefixtures("authentication")
def test_database_failure_closes_feed(app: Flask, clock: FakeClock, requests: Mock) -> None:
    requests.list_requests.side_effect = SQLAlchemyError()
    ws = FakeWebSocket(clock, [AUTH_MESSAGE])

    run_feed(app, ws)

    assert ws.closed is not None
    assert ws.closed[0] == feed.CLOSE_INTERNAL_ERROR


@pytest.mark.usefixtures("authentication")
def test_client_messages_do_not_speed_up_polling(
    app: Flask,
    clock: FakeClock,
    requests: Mock,
) -> None:
    ws = FakeWebSocket(clock, [AUTH_MESSAGE, "spam", "spam", "spam", None])

    run_feed(app, ws)

    assert requests.list_requests.call_count == 2


@pytest.mark.usefixtures("authentication", "requests")
def test_connection_slots_are_released(app: Flask, clock: FakeClock) -> None:
    for _ in range(feed.MAX_CONNECTIONS_PER_WORKER + 2):
        ws = FakeWebSocket(clock, [AUTH_MESSAGE])
        run_feed(app, ws)

        assert ws.closed is None
        assert len(ws.sent) == 1


@pytest.mark.usefixtures("authentication", "requests")
def test_concurrent_connections_are_limited(app: Flask) -> None:
    release = threading.Event()
    connected = threading.Barrier(feed.MAX_CONNECTIONS_PER_WORKER + 1)
    results: list[int | None] = []
    lock = threading.Lock()

    class BlockingWebSocket:
        def __init__(self) -> None:
            self.closed: int | None = None
            self.sent: list[str] = []
            self.timeouts: list[float | None] = []

        def send(self, data: str) -> None:
            self.sent.append(data)
            connected.wait(timeout=5)

        def receive(self, timeout: float | None = None) -> str | bytes | None:
            self.timeouts.append(timeout)

            if len(self.timeouts) == 1:
                return AUTH_MESSAGE

            release.wait(timeout=5)
            raise ClientDisconnectedError

        def close(self, reason: int | None = None, message: str | None = None) -> None:
            self.closed = reason if message else None

    def connect() -> None:
        ws = BlockingWebSocket()
        run_feed(app, ws)

        with lock:
            results.append(ws.closed)

    threads = [threading.Thread(target=connect) for _ in range(feed.MAX_CONNECTIONS_PER_WORKER + 2)]

    for thread in threads[: feed.MAX_CONNECTIONS_PER_WORKER]:
        thread.start()

    connected.wait(timeout=5)

    for thread in threads[feed.MAX_CONNECTIONS_PER_WORKER :]:
        thread.start()
        thread.join(timeout=5)

    release.set()

    for thread in threads:
        thread.join(timeout=5)

    assert (
        sorted(results, key=lambda code: code or 0)
        == [None] * feed.MAX_CONNECTIONS_PER_WORKER + [feed.CLOSE_TRY_AGAIN_LATER] * 2
    )
