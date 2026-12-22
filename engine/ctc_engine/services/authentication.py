"""Shared access token authentication service."""

from dataclasses import dataclass
from uuid import UUID

from redis import Redis
from sqlalchemy import select

from ctc_engine.database import Database
from ctc_engine.models.user import User, UserRole
from ctc_engine.services.jwt_service import (
    InvalidAccessTokenError,
    decode_access_token,
)


class AuthenticationError(RuntimeError):
    """Raised when authentication fails."""


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    user_id: UUID
    role: UserRole
    token_id: UUID
    expires_at: int


def revoked_token_key(token_id: UUID) -> str:
    """Build a Redis key for a revoked access token."""
    return f"ctc:auth:revoked:{token_id}"


class AuthenticationService:
    """Validate access tokens and resolve the current user identity."""

    def __init__(
        self,
        database: Database,
        redis_client: Redis,
        signing_key: bytes,
    ) -> None:
        self._database = database
        self._redis = redis_client
        self._signing_key = signing_key

    def authenticate(self, token: str) -> AuthenticatedUser:
        """Validate a token and load the user's current role."""
        try:
            claims = decode_access_token(
                token,
                self._signing_key,
            )
        except InvalidAccessTokenError:
            raise AuthenticationError("Invalid access token.") from None

        key = revoked_token_key(claims.token_id)

        if self._redis.get(key) is not None:
            raise AuthenticationError("Access token is revoked.")

        statement = select(User.role).where(User.id == claims.user_id)

        with self._database.session_factory() as session, session.begin():
            role = session.scalar(statement)

        if role is None:
            raise AuthenticationError("User does not exist.")

        try:
            user_role = UserRole(role)
        except ValueError:
            raise AuthenticationError("Invalid user role.") from None

        return AuthenticatedUser(
            user_id=claims.user_id,
            role=user_role,
            token_id=claims.token_id,
            expires_at=claims.expires_at,
        )
