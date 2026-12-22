"""Tests for authentication business logic."""

from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import pytest
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.services.jwt_service import (
    ACCESS_TOKEN_TTL_SECONDS,
    decode_access_token,
    derive_signing_key,
)
from ctc_engine.services.login_lockout import LoginLockout
from ctc_engine.services.login_service import (
    InvalidCredentialsError,
    LoginBlockedError,
    LoginService,
)
from ctc_engine.services.passwords import hash_password

pytestmark = pytest.mark.unit

EMAIL = "user@example.com"
PASSWORD = "ExamplePassword123!"


@pytest.fixture(scope="module")
def stored_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
def user_id() -> UUID:
    return uuid4()


@pytest.fixture
def signing_key() -> bytes:
    return derive_signing_key("a" * 64)


@pytest.fixture
def session(
    user_id: UUID,
    stored_hash: str,
) -> MagicMock:
    mock_session = MagicMock(spec=Session)

    result = mock_session.execute.return_value
    result.tuples.return_value.one_or_none.return_value = (
        user_id,
        stored_hash,
    )

    return mock_session


@pytest.fixture
def database(session: MagicMock) -> MagicMock:
    mock_database = MagicMock(spec=Database)

    mock_database.session_factory = MagicMock()
    mock_database.session_factory.return_value.__enter__.return_value = session

    return mock_database


@pytest.fixture
def lockout() -> MagicMock:
    mock_lockout = MagicMock(spec=LoginLockout)

    mock_lockout.is_blocked.return_value = False
    mock_lockout.record_failure.return_value = 1
    mock_lockout.record_success.return_value = True

    return mock_lockout


@pytest.fixture
def service(
    database: MagicMock,
    lockout: MagicMock,
    signing_key: bytes,
) -> LoginService:
    return LoginService(database, lockout, signing_key)


def test_successful_login(
    service: LoginService,
    lockout: MagicMock,
    session: MagicMock,
    user_id: UUID,
    signing_key: bytes,
) -> None:
    result = service.login(" User@Example.com ", PASSWORD)

    decoded = decode_access_token(
        result.access_token,
        signing_key,
    )

    assert decoded.user_id == user_id
    assert result.expires_in == ACCESS_TOKEN_TTL_SECONDS

    lockout.is_blocked.assert_called_once_with(EMAIL)
    lockout.record_success.assert_called_once_with(EMAIL)
    lockout.record_failure.assert_not_called()

    statement = session.execute.call_args.args[0]
    assert EMAIL in statement.compile().params.values()


def test_wrong_password(
    service: LoginService,
    lockout: MagicMock,
) -> None:
    with pytest.raises(InvalidCredentialsError):
        service.login(EMAIL, "wrong-password")

    lockout.record_failure.assert_called_once_with(EMAIL)
    lockout.record_success.assert_not_called()


def test_unknown_user(
    service: LoginService,
    session: MagicMock,
    lockout: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = session.execute.return_value
    result.tuples.return_value.one_or_none.return_value = None

    verifier = Mock(return_value=True)

    monkeypatch.setattr(
        "ctc_engine.services.login_service.verify_password",
        verifier,
    )

    with pytest.raises(InvalidCredentialsError):
        service.login(EMAIL, PASSWORD)

    verifier.assert_called_once()
    lockout.record_failure.assert_called_once_with(EMAIL)
    lockout.record_success.assert_not_called()


def test_third_failed_attempt(
    service: LoginService,
    lockout: MagicMock,
) -> None:
    lockout.record_failure.return_value = 3

    with pytest.raises(LoginBlockedError):
        service.login(EMAIL, "wrong-password")

    lockout.record_success.assert_not_called()


def test_already_blocked_user(
    service: LoginService,
    lockout: MagicMock,
    database: MagicMock,
) -> None:
    lockout.is_blocked.return_value = True

    with pytest.raises(LoginBlockedError):
        service.login(EMAIL, PASSWORD)

    database.session_factory.assert_not_called()


def test_concurrent_lockout(
    service: LoginService,
    lockout: MagicMock,
) -> None:
    lockout.record_success.return_value = False

    with pytest.raises(LoginBlockedError):
        service.login(EMAIL, PASSWORD)


def test_database_unavailable(
    service: LoginService,
    session: MagicMock,
) -> None:
    session.execute.side_effect = SQLAlchemyError("Database unavailable.")

    with pytest.raises(SQLAlchemyError):
        service.login(EMAIL, PASSWORD)


def test_redis_unavailable(
    service: LoginService,
    lockout: MagicMock,
    database: MagicMock,
) -> None:
    lockout.is_blocked.side_effect = RedisError("Redis unavailable.")

    with pytest.raises(RedisError):
        service.login(EMAIL, PASSWORD)

    database.session_factory.assert_not_called()
