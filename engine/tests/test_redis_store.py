"""Tests for Redis client infrastructure."""

from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from redis.exceptions import RedisError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.redis_store import RedisStore, get_redis_store

pytestmark = pytest.mark.unit


@pytest.fixture
def store(settings: Settings) -> Iterator[RedisStore]:
    manager = RedisStore(settings)

    try:
        yield manager
    finally:
        manager.close()


def test_redis_configuration(
    store: RedisStore,
    settings: Settings,
) -> None:
    pool = store.client.connection_pool
    options = pool.connection_kwargs

    assert options["host"] == settings.redis_host
    assert options["port"] == settings.redis_port
    assert options["db"] == settings.redis_database
    assert options["password"] == settings.redis_password
    assert options["decode_responses"] is True
    assert options["socket_timeout"] == 3
    assert options["socket_connect_timeout"] == 3
    assert options["protocol"] == 2
    assert pool.max_connections == 10


@pytest.mark.parametrize(
    ("value", "expected"),
    [(True, True), (False, False), (None, False)],
)
def test_connection_check(
    store: RedisStore,
    monkeypatch: pytest.MonkeyPatch,
    value: object,
    expected: bool,
) -> None:
    monkeypatch.setattr(
        store.client,
        "ping",
        Mock(return_value=value),
    )

    assert store.check_connection() is expected


def test_connection_failure(
    store: RedisStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        store.client,
        "ping",
        Mock(side_effect=RedisError("Redis unavailable")),
    )

    assert not store.check_connection()


def test_application_redis_store(settings: Settings) -> None:
    app = create_app(settings)

    with app.app_context():
        store = get_redis_store()

        try:
            assert app.extensions["ctc_redis"] is store
        finally:
            store.close()
            get_database().dispose()


def test_missing_redis_store(settings: Settings) -> None:
    app = create_app(settings)

    with app.app_context():
        store = get_redis_store()

        try:
            del app.extensions["ctc_redis"]

            with pytest.raises(RuntimeError, match="Redis is not initialized"):
                get_redis_store()
        finally:
            store.close()
            get_database().dispose()
