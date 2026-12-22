"""Tests for Redis access token revocation."""

from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from redis import Redis
from redis.exceptions import RedisError

from ctc_engine.services.authentication import revoked_token_key
from ctc_engine.services.token_revocation import revoke_access_token

pytestmark = pytest.mark.unit


@pytest.fixture
def redis_client() -> MagicMock:
    client = MagicMock(spec=Redis)
    client.set.return_value = True

    return client


def test_revoke_active_token(redis_client: MagicMock) -> None:
    token_id = uuid4()
    expires_at = int(datetime.now(UTC).timestamp()) + 600

    revoke_access_token(redis_client, token_id, expires_at)

    redis_client.set.assert_called_once_with(
        revoked_token_key(token_id),
        "1",
        exat=expires_at,
    )


def test_expired_token_is_not_stored(
    redis_client: MagicMock,
) -> None:
    expires_at = int(datetime.now(UTC).timestamp()) - 1

    revoke_access_token(
        redis_client,
        uuid4(),
        expires_at,
    )

    redis_client.set.assert_not_called()


@pytest.mark.parametrize("result", [False, None])
def test_unconfirmed_revocation(
    redis_client: MagicMock,
    result: object,
) -> None:
    redis_client.set.return_value = result
    expires_at = int(datetime.now(UTC).timestamp()) + 600

    with pytest.raises(RedisError):
        revoke_access_token(
            redis_client,
            uuid4(),
            expires_at,
        )


def test_redis_unavailable(redis_client: MagicMock) -> None:
    redis_client.set.side_effect = RedisError()
    expires_at = int(datetime.now(UTC).timestamp()) + 600

    with pytest.raises(RedisError):
        revoke_access_token(
            redis_client,
            uuid4(),
            expires_at,
        )
