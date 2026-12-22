"""Access token revocation using Redis."""

from datetime import UTC, datetime
from uuid import UUID

from redis import Redis
from redis.exceptions import RedisError

from ctc_engine.services.authentication import revoked_token_key


def revoke_access_token(
    redis_client: Redis,
    token_id: UUID,
    expires_at: int,
) -> None:
    """Revoke an access token until its original expiration time."""
    now = int(datetime.now(UTC).timestamp())

    if expires_at <= now:
        return

    result = redis_client.set(
        revoked_token_key(token_id),
        "1",
        exat=expires_at,
    )

    if result is not True:
        raise RedisError("Token revocation was not confirmed.")
