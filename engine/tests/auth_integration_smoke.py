"""Integration smoke test for authentication through the Docker gateway."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.client import HTTPConnection
from secrets import token_urlsafe
from time import monotonic, sleep
from uuid import uuid4

from sqlalchemy import delete

from ctc_engine.config import load_settings
from ctc_engine.database import Database
from ctc_engine.models.user import User
from ctc_engine.redis_store import RedisStore
from ctc_engine.services.authentication import revoked_token_key
from ctc_engine.services.jwt_service import (
    decode_access_token,
    derive_signing_key,
)
from ctc_engine.services.login_lockout import (
    LoginLockout,
    login_attempt_key,
)
from ctc_engine.services.passwords import hash_password


def post_auth(
    action: str,
    payload: dict[str, str] | None = None,
    *,
    token: str | None = None,
) -> tuple[int, object]:
    """Send a real HTTP request through Nginx."""
    connection = HTTPConnection("gateway", 8080, timeout=15)

    headers = {
        "Content-Type": "application/json",
    }

    if token is not None:
        headers["Authorization"] = f"Bearer {token}"

    try:
        connection.request(
            "POST",
            f"/api/auth/{action}",
            body=json.dumps(payload or {}).encode("utf-8"),
            headers=headers,
        )

        response = connection.getresponse()
        body: object = json.loads(response.read())

        return response.status, body
    finally:
        connection.close()


def expect_status(
    result: tuple[int, object],
    expected: int,
) -> object:
    status, body = result

    assert status == expected, f"Expected HTTP {expected}, received HTTP {status}."

    return body


def extract_token(body: object) -> str:
    assert isinstance(body, dict)
    assert body.get("token_type") == "Bearer"
    assert body.get("expires_in") == 3600

    token: object = body.get("access_token")

    assert isinstance(token, str)

    return token


def run() -> None:
    """Exercise the complete authentication workflow."""
    settings = load_settings()
    database = Database(settings)
    store = RedisStore(settings)

    redis_client = store.client
    lockout = LoginLockout(redis_client)

    signing_key = derive_signing_key(settings.flask_secret_key)

    user_id = uuid4()
    email = f"auth-test-{user_id.hex}@example.test"
    unknown_email = f"unknown-{uuid4().hex}@example.test"

    password = token_urlsafe(24)

    attempt_key = login_attempt_key(email)
    unknown_key = login_attempt_key(unknown_email)

    revoked_keys: list[str] = []

    correct_credentials = {
        "email": email,
        "password": password,
    }

    wrong_credentials = {
        "email": email,
        "password": password + "-wrong",
    }

    try:
        with database.session_factory.begin() as session:
            session.add(
                User(
                    id=user_id,
                    first_name="Auth",
                    last_name="Integration",
                    email=email,
                    password_hash=hash_password(password),
                    date_of_birth=date(2000, 1, 1),
                    gender="other",
                    country="Serbia",
                    street="Test Street",
                    street_number="1",
                    role="angler",
                )
            )

        # Unknown account must be rejected.
        expect_status(
            post_auth(
                "login",
                {
                    "email": unknown_email,
                    "password": password,
                },
            ),
            401,
        )

        # A successful login must reset previous failures.
        for _ in range(2):
            expect_status(
                post_auth("login", wrong_credentials),
                401,
            )

        first_token = extract_token(
            expect_status(
                post_auth("login", correct_credentials),
                200,
            )
        )

        assert redis_client.get(attempt_key) is None

        # Three new failures must block login.
        for expected in (401, 401, 429):
            expect_status(
                post_auth("login", wrong_credentials),
                expected,
            )

        ttl: object = redis_client.ttl(attempt_key)

        assert isinstance(ttl, int)
        assert 890 <= ttl <= 900

        expect_status(
            post_auth("login", correct_credentials),
            429,
        )

        # Shorten only this temporary test key's TTL.
        assert redis_client.expire(attempt_key, 5) is True

        expect_status(
            post_auth("login", wrong_credentials),
            429,
        )

        remaining: object = redis_client.ttl(attempt_key)

        assert isinstance(remaining, int)
        assert 0 <= remaining <= 5

        deadline = monotonic() + 8

        while lockout.is_blocked(email) and monotonic() < deadline:
            sleep(0.1)

        assert not lockout.is_blocked(email)

        second_token = extract_token(
            expect_status(
                post_auth("login", correct_credentials),
                200,
            )
        )

        # Each token must be independently revocable.
        for token in (second_token, first_token):
            claims = decode_access_token(token, signing_key)
            key = revoked_token_key(claims.token_id)
            revoked_keys.append(key)

            assert claims.user_id == user_id

            expect_status(
                post_auth("logout", token=token),
                200,
            )

            token_ttl: object = redis_client.ttl(key)

            assert isinstance(token_ttl, int)
            assert 0 < token_ttl <= 3600

            expect_status(
                post_auth("logout", token=token),
                401,
            )

        # Concurrent failures must not lose counter updates.
        with ThreadPoolExecutor(max_workers=6) as executor:
            counts = list(
                executor.map(
                    lockout.record_failure,
                    [email] * 6,
                )
            )

        assert sorted(counts) == [1, 2, 3, 3, 3, 3]
        assert lockout.is_blocked(email)

        sys.stdout.write("AUTH INTEGRATION TEST PASSED\n")

    finally:
        try:
            with database.session_factory.begin() as session:
                session.execute(delete(User).where(User.id == user_id))

            redis_client.delete(
                attempt_key,
                unknown_key,
                *revoked_keys,
            )
        finally:
            store.close()
            database.dispose()


if __name__ == "__main__":
    run()
