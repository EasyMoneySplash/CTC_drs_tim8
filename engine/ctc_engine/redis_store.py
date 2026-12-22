"""Redis infrastructure and connection management."""

from flask import current_app
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from ctc_engine.config import Settings


class RedisStore:
    """Manage Redis connections for the Engine application."""

    def __init__(self, settings: Settings) -> None:
        self.client: Redis = Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_database,
            password=settings.redis_password,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
            max_connections=10,
            health_check_interval=30,
            protocol=2,
            retry=Retry(NoBackoff(), 0),
        )

    def check_connection(self) -> bool:
        """Check whether Redis is reachable."""
        try:
            return self.client.ping() is True
        except RedisError:
            return False

    def close(self) -> None:
        """Close the Redis client and its connection pool."""
        self.client.close()


def get_redis_store() -> RedisStore:
    """Retrieve the Redis manager from the active application."""
    store = current_app.extensions.get("ctc_redis")

    if not isinstance(store, RedisStore):
        raise RuntimeError("Redis is not initialized.")

    return store
