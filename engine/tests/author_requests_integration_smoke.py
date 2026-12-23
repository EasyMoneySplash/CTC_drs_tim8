"""Integration smoke test for author requests and the admin WebSocket through Nginx."""

import json
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date
from http.client import HTTPConnection
from secrets import token_urlsafe
from time import monotonic, sleep
from uuid import UUID, uuid4

from simple_websocket import Client, ConnectionClosed
from sqlalchemy import delete

from ctc_engine.config import load_settings
from ctc_engine.database import Database
from ctc_engine.models.user import User
from ctc_engine.services.passwords import hash_password

GATEWAY_HOST = "gateway"
GATEWAY_PORT = 8080
FEED_URL = f"ws://{GATEWAY_HOST}:{GATEWAY_PORT}/api/admin/author-requests/live"

CLOSE_TRY_AGAIN_LATER = 1013
CLOSE_UNAUTHORIZED = 4401
CLOSE_FORBIDDEN = 4403

type Snapshot = list[dict[str, object]]


def api(
    method: str,
    path: str,
    *,
    token: str | None = None,
    payload: dict[str, str] | None = None,
) -> tuple[int, object]:
    """Send a real HTTP request through Nginx."""
    connection = HTTPConnection(GATEWAY_HOST, GATEWAY_PORT, timeout=15)
    headers = {"Content-Type": "application/json"}

    if token is not None:
        headers["Authorization"] = f"Bearer {token}"

    try:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()

        return response.status, json.loads(data) if data else None
    finally:
        connection.close()


def expect(result: tuple[int, object], status: int) -> dict[str, object]:
    received, body = result

    assert received == status, f"Expected HTTP {status}, received HTTP {received}: {body}"
    assert isinstance(body, dict)

    return body


def login(email: str, password: str) -> str:
    body = expect(
        api("POST", "/api/auth/login", payload={"email": email, "password": password}), 200
    )
    token = body["access_token"]

    assert isinstance(token, str)

    return token


def open_feed(token: str | None, *, origin: str | None = None) -> Client:
    """Connect to the feed and send the authentication message."""
    headers = {} if origin is None else {"Origin": origin}
    client = Client.connect(FEED_URL, headers=headers)

    if token is not None:
        # The server may reject a forbidden origin before the token arrives.
        with suppress(ConnectionClosed):
            client.send(json.dumps({"type": "auth", "token": token}))

    return client


def wait_for_snapshot(
    client: Client,
    accept: Callable[[Snapshot], bool],
    timeout: float = 10,
) -> Snapshot:
    """Read feed messages until one satisfies the condition."""
    deadline = monotonic() + timeout

    while (remaining := deadline - monotonic()) > 0:
        message = client.receive(timeout=remaining)

        if message is None:
            break

        payload = json.loads(message)

        assert payload["type"] == "author_requests"

        requests: Snapshot = payload["requests"]

        if accept(requests):
            return requests

    raise AssertionError("Expected feed update was not received in time.")


def wait_for_close(client: Client, timeout: float = 10) -> int:
    """Return the close code the server used."""
    deadline = monotonic() + timeout

    try:
        while monotonic() < deadline:
            client.receive(timeout=deadline - monotonic())
    except ConnectionClosed as closed:
        code: int = int(closed.reason)
        return code

    raise AssertionError("Server did not close the connection in time.")


def user_ids(requests: Snapshot) -> set[str]:
    ids: set[str] = set()

    for request in requests:
        user = request["user"]

        assert isinstance(user, dict)
        ids.add(str(user["id"]))

    return ids


def make_user(user_id: UUID, role: str, password: str) -> User:
    return User(
        id=user_id,
        first_name="Author",
        last_name="Integration",
        email=f"author-test-{user_id.hex}@example.test",
        password_hash=hash_password(password),
        date_of_birth=date(2000, 1, 1),
        gender="other",
        country="Serbia",
        street="Test Street",
        street_number="1",
        role=role,
    )


def run() -> None:
    """Exercise author requests, decisions and the real-time admin feed."""
    settings = load_settings()
    database = Database(settings)

    password = token_urlsafe(24)
    admin_id, first_id, second_id = uuid4(), uuid4(), uuid4()
    users = [
        make_user(admin_id, "admin", password),
        make_user(first_id, "angler", password),
        make_user(second_id, "angler", password),
    ]
    clients: list[Client] = []

    try:
        with database.session_factory.begin() as session:
            session.add_all(users)

        admin_token, first_token, second_token = (login(user.email, password) for user in users)

        # Only administrators with a valid token and a same-site origin may subscribe.
        assert wait_for_close(open_feed(first_token)) == CLOSE_FORBIDDEN
        assert wait_for_close(open_feed("not.a.token")) == CLOSE_UNAUTHORIZED
        assert wait_for_close(open_feed(None), timeout=15) == CLOSE_UNAUTHORIZED
        assert (
            wait_for_close(open_feed(admin_token, origin="http://evil.example.test"))
            == CLOSE_FORBIDDEN
        )

        # Several administrator tabs receive the same real-time update.
        # A browser page served by the gateway sends its own origin, including the port.
        same_site = f"http://{GATEWAY_HOST}:{GATEWAY_PORT}"
        clients = [
            open_feed(admin_token),
            open_feed(admin_token, origin=same_site),
            open_feed(admin_token, origin=f"http://{GATEWAY_HOST}"),
        ]

        for client in clients:
            wait_for_snapshot(client, lambda requests: str(first_id) not in user_ids(requests))

        first_request = expect(api("POST", "/api/users/me/author-requests", token=first_token), 201)

        for client in clients:
            wait_for_snapshot(client, lambda requests: str(first_id) in user_ids(requests))

        # Other endpoints stay available while feeds are open.
        def profile_status(_: int) -> int:
            return api("GET", "/api/users/me", token=second_token)[0]

        started = monotonic()

        with ThreadPoolExecutor(max_workers=12) as executor:
            statuses = list(executor.map(profile_status, range(24)))

        assert statuses == [200] * 24
        assert monotonic() - started < 10

        # Concurrent duplicate requests create exactly one pending request.
        def create_second(_: int) -> int:
            return api("POST", "/api/users/me/author-requests", token=second_token)[0]

        with ThreadPoolExecutor(max_workers=8) as executor:
            created = sorted(executor.map(create_second, range(8)))

        assert created == [201] + [409] * 7

        second_request = expect(
            api("GET", "/api/users/me/author-requests", token=second_token), 200
        )
        second_body = second_request["request"]

        assert isinstance(second_body, dict)

        # Concurrent opposite decisions: exactly one wins.
        decision_path = f"/api/admin/author-requests/{second_body['id']}"
        decisions = [
            {"decision": "approve"},
            {"decision": "reject", "reason": "Nedostaju podaci."},
        ] * 3

        def decide(payload: dict[str, str]) -> int:
            return api("PATCH", decision_path, token=admin_token, payload=payload)[0]

        with ThreadPoolExecutor(max_workers=6) as executor:
            outcomes = sorted(executor.map(decide, decisions))

        assert outcomes == [200] + [409] * 5

        # Validation and authorization of decisions.
        first_path = f"/api/admin/author-requests/{first_request['id']}"

        expect(api("PATCH", first_path, token=admin_token, payload={"decision": "reject"}), 400)
        expect(api("PATCH", first_path, token=first_token, payload={"decision": "approve"}), 403)

        # A rejection with a reason is visible to the user, and the feed drops the request.
        rejected = expect(
            api(
                "PATCH",
                first_path,
                token=admin_token,
                payload={"decision": "reject", "reason": "Potrebno je više detalja."},
            ),
            200,
        )

        assert rejected["rejection_reason"] == "Potrebno je više detalja."

        for client in clients:
            wait_for_snapshot(client, lambda requests: str(first_id) not in user_ids(requests))

        mine = expect(api("GET", "/api/users/me/author-requests", token=first_token), 200)
        assert isinstance(mine["request"], dict)
        assert mine["request"]["status"] == "rejected"

        # The user may apply again and an approval grants the author role.
        again = expect(api("POST", "/api/users/me/author-requests", token=first_token), 201)
        expect(
            api(
                "PATCH",
                f"/api/admin/author-requests/{again['id']}",
                token=admin_token,
                payload={"decision": "approve"},
            ),
            200,
        )

        assert expect(api("GET", "/api/users/me", token=first_token), 200)["role"] == "author"
        expect(api("POST", "/api/users/me/author-requests", token=first_token), 409)

        # Logging out revokes the token, which closes every open feed.
        expect(api("POST", "/api/auth/logout", token=admin_token), 200)

        for client in clients:
            assert wait_for_close(client) == CLOSE_UNAUTHORIZED

        # The administrator reconnects with a new token.
        admin_token = login(users[0].email, password)
        clients = [open_feed(admin_token)]
        wait_for_snapshot(clients[0], lambda _: True)
        clients[0].close()

        sleep(1)

        # Each worker keeps threads free for REST calls by limiting open feeds.
        clients = [open_feed(admin_token) for _ in range(10)]
        rejected_codes: list[int] = []
        accepted = 0

        for client in clients:
            try:
                message = client.receive(timeout=10)
            except ConnectionClosed as closed:
                rejected_codes.append(int(closed.reason))
            else:
                assert message is not None
                accepted += 1

        assert 1 <= accepted <= 8, accepted
        assert rejected_codes
        assert set(rejected_codes) == {CLOSE_TRY_AGAIN_LATER}

        with ThreadPoolExecutor(max_workers=8) as executor:
            statuses = list(executor.map(profile_status, range(16)))

        assert statuses == [200] * 16

        sys.stdout.write("AUTHOR REQUESTS INTEGRATION TEST PASSED\n")

    finally:
        for client in clients:
            with suppress(ConnectionClosed):
                client.close()

        try:
            with database.session_factory.begin() as session:
                session.execute(delete(User).where(User.id.in_([admin_id, first_id, second_id])))
        finally:
            database.dispose()


if __name__ == "__main__":
    run()
