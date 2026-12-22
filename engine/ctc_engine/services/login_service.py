"""Authentication business logic."""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select

from ctc_engine.database import Database
from ctc_engine.models.user import User
from ctc_engine.services.jwt_service import (
    ACCESS_TOKEN_TTL_SECONDS,
    create_access_token,
)
from ctc_engine.services.login_lockout import (
    MAX_FAILED_ATTEMPTS,
    LoginLockout,
)
from ctc_engine.services.passwords import hash_password, verify_password

_DUMMY_HASH = hash_password("ctc-non-account-placeholder")


class InvalidCredentialsError(RuntimeError):
    """Raised when login credentials are incorrect."""


class LoginBlockedError(RuntimeError):
    """Raised when login is temporarily blocked."""


@dataclass(frozen=True, slots=True)
class LoginResult:
    access_token: str = field(repr=False)
    expires_in: int


class LoginService:
    """Authenticate users and issue access tokens."""

    def __init__(
        self,
        database: Database,
        lockout: LoginLockout,
        signing_key: bytes,
    ) -> None:
        self._database = database
        self._lockout = lockout
        self._signing_key = signing_key

    def _load_credentials(
        self,
        email: str,
    ) -> tuple[UUID | None, str]:
        """Load only the credentials required for authentication."""
        statement = select(
            User.id,
            User.password_hash,
        ).where(User.email == email)

        with self._database.session_factory() as session, session.begin():
            credentials = session.execute(statement).tuples().one_or_none()

            if credentials is None:
                return None, _DUMMY_HASH

            return credentials

    def login(
        self,
        email: str,
        password: str,
    ) -> LoginResult:
        """Validate credentials and issue a signed access token."""
        normalized_email = email.strip().lower()

        if self._lockout.is_blocked(normalized_email):
            raise LoginBlockedError("Login temporarily blocked.")

        user_id, stored_hash = self._load_credentials(normalized_email)

        valid_password = verify_password(password, stored_hash)

        if user_id is None or not valid_password:
            attempts = self._lockout.record_failure(normalized_email)

            if attempts >= MAX_FAILED_ATTEMPTS:
                raise LoginBlockedError("Login temporarily blocked.")

            raise InvalidCredentialsError("Invalid email or password.")

        if not self._lockout.record_success(normalized_email):
            raise LoginBlockedError("Login temporarily blocked.")

        return LoginResult(
            access_token=create_access_token(
                user_id,
                self._signing_key,
            ),
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
        )
