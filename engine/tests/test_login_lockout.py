"""Tests for Redis login attempt tracking."""

from unittest.mock import MagicMock, call

import pytest
from redis import Redis
from redis.client import Pipeline
from redis.exceptions import RedisError, WatchError

from ctc_engine.services.login_lockout import (
    LOCKOUT_SECONDS,
    MAX_TRANSACTION_RETRIES,
    LoginLockout,
    login_attempt_key,
)

pytestmark = pytest.mark.unit

EMAIL = "user@example.com"


@pytest.fixture
def client() -> MagicMock:
    return MagicMock(spec=Redis)


@pytest.fixture
def pipeline(client: MagicMock) -> MagicMock:
    mock_pipeline = MagicMock(spec=Pipeline)

    client.pipeline.return_value.__enter__.return_value = mock_pipeline

    return mock_pipeline


def test_email_normalization() -> None:
    first = login_attempt_key(" User@Example.com ")
    second = login_attempt_key("user@example.com")

    assert first == second
    assert first.startswith("ctc:auth:login_attempts:")
    assert "user@example.com" not in first


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, False), ("1", False), ("2", False), ("3", True)],
)
def test_blocked_status(
    client: MagicMock,
    value: object,
    expected: bool,
) -> None:
    client.get.return_value = value

    assert LoginLockout(client).is_blocked(EMAIL) is expected


@pytest.mark.parametrize("value", ["invalid", "4", 3])
def test_invalid_counter(
    client: MagicMock,
    value: object,
) -> None:
    client.get.return_value = value

    with pytest.raises(RedisError):
        LoginLockout(client).is_blocked(EMAIL)


@pytest.mark.parametrize(
    ("previous", "expected"),
    [(None, 1), ("1", 2), ("2", 3)],
)
def test_record_failure(
    client: MagicMock,
    pipeline: MagicMock,
    previous: object,
    expected: int,
) -> None:
    pipeline.get.return_value = previous

    lockout = LoginLockout(client)
    key = login_attempt_key(EMAIL)

    assert lockout.record_failure(EMAIL) == expected

    pipeline.watch.assert_called_once_with(key)
    pipeline.multi.assert_called_once_with()
    pipeline.set.assert_called_once_with(
        key,
        expected,
        ex=LOCKOUT_SECONDS,
    )
    pipeline.execute.assert_called_once()


def test_blocked_account_is_not_modified(
    client: MagicMock,
    pipeline: MagicMock,
) -> None:
    pipeline.get.return_value = "3"

    lockout = LoginLockout(client)

    assert lockout.record_failure(EMAIL) == 3
    assert not lockout.record_success(EMAIL)

    pipeline.set.assert_not_called()
    pipeline.delete.assert_not_called()
    pipeline.execute.assert_not_called()


def test_successful_login_clears_counter(
    client: MagicMock,
    pipeline: MagicMock,
) -> None:
    pipeline.get.return_value = "2"

    assert LoginLockout(client).record_success(EMAIL)

    pipeline.delete.assert_called_once_with(login_attempt_key(EMAIL))
    pipeline.execute.assert_called_once()


def test_concurrent_failure_retries_transaction(
    client: MagicMock,
    pipeline: MagicMock,
) -> None:
    pipeline.get.side_effect = ["1", "2"]
    pipeline.execute.side_effect = [WatchError(), None]

    key = login_attempt_key(EMAIL)

    assert LoginLockout(client).record_failure(EMAIL) == 3

    assert pipeline.set.call_args_list == [
        call(key, 2, ex=LOCKOUT_SECONDS),
        call(key, 3, ex=LOCKOUT_SECONDS),
    ]


def test_success_cannot_clear_concurrent_lockout(
    client: MagicMock,
    pipeline: MagicMock,
) -> None:
    pipeline.get.side_effect = ["2", "3"]
    pipeline.execute.side_effect = WatchError()

    assert not LoginLockout(client).record_success(EMAIL)

    assert pipeline.execute.call_count == 1


def test_transaction_retry_limit(
    client: MagicMock,
    pipeline: MagicMock,
) -> None:
    pipeline.get.return_value = None
    pipeline.execute.side_effect = WatchError()

    with pytest.raises(RedisError, match="retry limit"):
        LoginLockout(client).record_failure(EMAIL)

    assert pipeline.execute.call_count == MAX_TRANSACTION_RETRIES


def test_redis_unavailable(client: MagicMock) -> None:
    client.get.side_effect = RedisError("Redis unavailable")

    with pytest.raises(RedisError):
        LoginLockout(client).is_blocked(EMAIL)
