"""Tests for access token authentication."""

from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.models.user import UserRole
from ctc_engine.services.authentication import (
    AuthenticationError,
    AuthenticationService,
    revoked_token_key,
)
from ctc_engine.services.jwt_service import (
    create_access_token,
    decode_access_token,
    derive_signing_key,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def user_id() -> UUID:
    return uuid4()


@pytest.fixture
def signing_key() -> bytes:
    return derive_signing_key("a" * 64)


@pytest.fixture
def token(user_id: UUID, signing_key: bytes) -> str:
    return create_access_token(user_id, signing_key)


@pytest.fixture
def session() -> MagicMock:
    mock_session = MagicMock(spec=Session)
    mock_session.scalar.return_value = "angler"

    return mock_session


@pytest.fixture
def database(session: MagicMock) -> MagicMock:
    mock_database = MagicMock(spec=Database)
    mock_database.session_factory = MagicMock()
    mock_database.session_factory.return_value.__enter__.return_value = session

    return mock_database


@pytest.fixture
def redis_client() -> MagicMock:
    mock_redis = MagicMock(spec=Redis)
    mock_redis.get.return_value = None

    return mock_redis


@pytest.fixture
def service(
    database: MagicMock,
    redis_client: MagicMock,
    signing_key: bytes,
) -> AuthenticationService:
    return AuthenticationService(
        database,
        redis_client,
        signing_key,
    )


def test_valid_token(
    service: AuthenticationService,
    redis_client: MagicMock,
    token: str,
    user_id: UUID,
    signing_key: bytes,
) -> None:
    identity = service.authenticate(token)
    claims = decode_access_token(token, signing_key)

    assert identity.user_id == user_id
    assert identity.role == UserRole.ANGLER
    assert identity.token_id == claims.token_id
    assert identity.expires_at == claims.expires_at

    redis_client.get.assert_called_once_with(revoked_token_key(claims.token_id))


def test_invalid_token(
    service: AuthenticationService,
    database: MagicMock,
    redis_client: MagicMock,
) -> None:
    with pytest.raises(AuthenticationError):
        service.authenticate("invalid-token")

    redis_client.get.assert_not_called()
    database.session_factory.assert_not_called()


def test_revoked_token(
    service: AuthenticationService,
    redis_client: MagicMock,
    database: MagicMock,
    token: str,
) -> None:
    redis_client.get.return_value = "1"

    with pytest.raises(AuthenticationError):
        service.authenticate(token)

    database.session_factory.assert_not_called()


def test_deleted_user(
    service: AuthenticationService,
    session: MagicMock,
    token: str,
) -> None:
    session.scalar.return_value = None

    with pytest.raises(AuthenticationError):
        service.authenticate(token)


def test_invalid_role(
    service: AuthenticationService,
    session: MagicMock,
    token: str,
) -> None:
    session.scalar.return_value = "unknown"

    with pytest.raises(AuthenticationError):
        service.authenticate(token)


def test_role_is_read_from_database(
    service: AuthenticationService,
    session: MagicMock,
    token: str,
) -> None:
    session.scalar.side_effect = ["angler", "author"]

    first = service.authenticate(token)
    second = service.authenticate(token)

    assert first.role == UserRole.ANGLER
    assert second.role == UserRole.AUTHOR


def test_redis_unavailable(
    service: AuthenticationService,
    redis_client: MagicMock,
    token: str,
) -> None:
    redis_client.get.side_effect = RedisError()

    with pytest.raises(RedisError):
        service.authenticate(token)


def test_database_unavailable(
    service: AuthenticationService,
    session: MagicMock,
    token: str,
) -> None:
    session.scalar.side_effect = SQLAlchemyError()

    with pytest.raises(SQLAlchemyError):
        service.authenticate(token)
