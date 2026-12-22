"""Redis-based tracking of failed login attempts."""

import hashlib

from redis import Redis
from redis.exceptions import RedisError, WatchError

MAX_FAILED_ATTEMPTS = 3
LOCKOUT_SECONDS = 900
MAX_TRANSACTION_RETRIES = 10


def login_attempt_key(email: str) -> str:
    """Build a Redis key for a normalized email address."""
    normalized_email = email.strip().lower()

    digest = hashlib.sha256(normalized_email.encode("utf-8")).hexdigest()

    return f"ctc:auth:login_attempts:{digest}"


def _read_count(value: object) -> int:
    """Validate a login attempt counter stored in Redis."""
    if value is None:
        return 0

    if isinstance(value, str) and value in ("1", "2", "3"):
        return int(value)

    raise RedisError("Invalid login attempt counter.")


class LoginLockout:
    """Manage failed login attempts and temporary account lockouts."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    def is_blocked(self, email: str) -> bool:
        """Check whether login is temporarily blocked."""
        key = login_attempt_key(email)
        count = _read_count(self._client.get(key))

        return count >= MAX_FAILED_ATTEMPTS

    def record_failure(self, email: str) -> int:
        """Record a failed login attempt and return the counter."""
        return self._update(email, successful=False)

    def record_success(self, email: str) -> bool:
        """Clear failed attempts unless the account is already blocked."""
        return self._update(email, successful=True) < MAX_FAILED_ATTEMPTS

    def _update(self, email: str, *, successful: bool) -> int:
        key = login_attempt_key(email)

        for _ in range(MAX_TRANSACTION_RETRIES):
            try:
                with self._client.pipeline() as pipeline:
                    pipeline.watch(key)  # type: ignore[no-untyped-call]

                    count = _read_count(pipeline.get(key))

                    if count >= MAX_FAILED_ATTEMPTS:
                        return count

                    pipeline.multi()

                    if successful:
                        new_count = 0
                        pipeline.delete(key)
                    else:
                        new_count = count + 1
                        pipeline.set(
                            key,
                            new_count,
                            ex=LOCKOUT_SECONDS,
                        )

                    pipeline.execute()
                    return new_count

            except WatchError:
                continue

        raise RedisError("Login attempt transaction retry limit reached.")
