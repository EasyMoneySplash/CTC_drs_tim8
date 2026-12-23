"""Real-time WebSocket feed of pending author requests for administrators."""

import json
from threading import BoundedSemaphore
from time import monotonic
from typing import Protocol
from urllib.parse import urlsplit

from flask import Flask, request
from flask_sock import Sock
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine.auth_middleware import MAX_ACCESS_TOKEN_LENGTH, get_authentication_service
from ctc_engine.models.author_request import AuthorRequestStatus
from ctc_engine.models.user import UserRole
from ctc_engine.routes.admin import get_author_request_service
from ctc_engine.services.authentication import AuthenticationError
from ctc_engine.services.public_author_request import public_author_request

LIVE_AUTHOR_REQUESTS_PATH = "/api/admin/author-requests/live"

AUTH_TIMEOUT_SECONDS = 5.0
POLL_INTERVAL_SECONDS = 2.0
HEARTBEAT_SECONDS = 25
MAX_MESSAGE_BYTES = 4096
MAX_CONNECTIONS_PER_WORKER = 4

CLOSE_INTERNAL_ERROR = 1011
CLOSE_TRY_AGAIN_LATER = 1013
CLOSE_UNAUTHORIZED = 4401
CLOSE_FORBIDDEN = 4403

# Each open feed occupies one Gunicorn thread; the limit keeps threads free for REST calls.
_connection_slots = BoundedSemaphore(MAX_CONNECTIONS_PER_WORKER)


class WebSocketConnection(Protocol):
    def send(self, data: str) -> None: ...

    def receive(self, timeout: float | None = None) -> str | bytes | None: ...

    def close(self, reason: int | None = None, message: str | None = None) -> None: ...


class FeedClosedError(Exception):
    """Raised to end the feed after the connection was closed with a reason."""


def origin_allowed(origin: str | None, host: str) -> bool:
    """Allow clients without an Origin header and same-host browser pages."""
    if origin is None:
        return True

    origin_host = urlsplit(origin).hostname
    request_host = urlsplit(f"//{host}").hostname

    return origin_host is not None and origin_host == request_host


def read_auth_token(message: str | bytes | None) -> str | None:
    """Extract the access token from the first client message."""
    if not isinstance(message, str):
        return None

    try:
        payload: object = json.loads(message)
    except ValueError:
        return None

    if not isinstance(payload, dict) or payload.get("type") != "auth":
        return None

    token: object = payload.get("token")

    if not isinstance(token, str) or not token or len(token) > MAX_ACCESS_TOKEN_LENGTH:
        return None

    return token


def _close(ws: WebSocketConnection, reason: int, message: str) -> FeedClosedError:
    ws.close(reason=reason, message=message)
    return FeedClosedError(message)


def _require_admin(ws: WebSocketConnection, token: str) -> None:
    """Re-validate the token: signature, expiry, revocation and the current role."""
    try:
        identity = get_authentication_service().authenticate(token)
    except AuthenticationError:
        raise _close(ws, CLOSE_UNAUTHORIZED, "Valid authentication is required.") from None
    except (SQLAlchemyError, RedisError):
        raise _close(ws, CLOSE_INTERNAL_ERROR, "Service is temporarily unavailable.") from None

    if identity.role is not UserRole.ADMIN:
        raise _close(ws, CLOSE_FORBIDDEN, "Administrator role is required.")


def _pending_snapshot(ws: WebSocketConnection) -> str:
    try:
        pending = get_author_request_service().list_requests(AuthorRequestStatus.PENDING)
    except SQLAlchemyError:
        raise _close(ws, CLOSE_INTERNAL_ERROR, "Service is temporarily unavailable.") from None

    return json.dumps(
        {
            "type": "author_requests",
            "requests": [public_author_request(item) for item in pending],
        }
    )


def serve_author_request_feed(ws: WebSocketConnection) -> None:
    """Authenticate an administrator and push pending requests whenever they change."""
    if not origin_allowed(request.headers.get("Origin"), request.host):
        raise _close(ws, CLOSE_FORBIDDEN, "Origin is not allowed.")

    token = read_auth_token(ws.receive(timeout=AUTH_TIMEOUT_SECONDS))

    if token is None:
        raise _close(ws, CLOSE_UNAUTHORIZED, "Valid authentication is required.")

    last_snapshot: str | None = None
    next_poll = 0.0

    while True:
        if monotonic() >= next_poll:
            _require_admin(ws, token)
            snapshot = _pending_snapshot(ws)

            if snapshot != last_snapshot:
                ws.send(snapshot)
                last_snapshot = snapshot

            next_poll = monotonic() + POLL_INTERVAL_SECONDS

        # Client messages are ignored; waiting here also keeps polling at a fixed rate.
        ws.receive(timeout=max(0.0, next_poll - monotonic()))


def author_request_feed(ws: WebSocketConnection) -> None:
    """Entry point for one WebSocket connection."""
    if not _connection_slots.acquire(blocking=False):
        ws.close(reason=CLOSE_TRY_AGAIN_LATER, message="Too many live connections.")
        return

    try:
        serve_author_request_feed(ws)
    except FeedClosedError:
        return
    finally:
        _connection_slots.release()


def register_author_request_socket(app: Flask) -> None:
    """Attach the WebSocket route; pings every 25 seconds keep proxies from timing out."""
    app.config["SOCK_SERVER_OPTIONS"] = {
        "ping_interval": HEARTBEAT_SECONDS,
        "max_message_size": MAX_MESSAGE_BYTES,
        # Nginx forwards Host without the port, so the library's exact
        # same-origin check rejects every browser; origin_allowed() checks it.
        "cors_allowed_origins": "*",
    }

    sock = Sock(app)
    sock.route(LIVE_AUTHOR_REQUESTS_PATH)(author_request_feed)
