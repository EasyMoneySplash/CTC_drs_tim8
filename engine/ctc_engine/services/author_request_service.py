"""Author role request business logic."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.models.author_request import AuthorRequest, AuthorRequestStatus
from ctc_engine.models.user import User, UserRole
from ctc_engine.services.author_request_validation import AuthorRequestDecision, Decision
from ctc_engine.services.profile_service import UserNotFoundError

PENDING_UNIQUE_INDEX = "uq_author_requests_pending_user"


class AuthorRequestNotAllowedError(RuntimeError):
    """Raised when the user already has the author or administrator role."""


class AuthorRequestPendingError(RuntimeError):
    """Raised when the user already has a request waiting for a decision."""


class AuthorRequestNotFoundError(RuntimeError):
    """Raised when the requested author request does not exist."""


class AuthorRequestAlreadyDecidedError(RuntimeError):
    """Raised when an administrator decides an already decided request."""


@dataclass(frozen=True, slots=True)
class AuthorRequestView:
    id: UUID
    status: str
    rejection_reason: str | None
    created_at: datetime
    decided_at: datetime | None
    user_id: UUID
    first_name: str
    last_name: str
    email: str


def _view(request: AuthorRequest, user: User) -> AuthorRequestView:
    return AuthorRequestView(
        id=request.id,
        status=request.status,
        rejection_reason=request.rejection_reason,
        created_at=request.created_at,
        decided_at=request.decided_at,
        user_id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
    )


def _joined() -> Select[tuple[AuthorRequest, User]]:
    return select(AuthorRequest, User).join(User, User.id == AuthorRequest.user_id)


def _lock_user(session: Session, user_id: UUID) -> User:
    user = session.scalar(select(User).where(User.id == user_id).with_for_update())

    if user is None:
        raise UserNotFoundError("User does not exist.")

    return user


class AuthorRequestService:
    """Create author role requests and record administrator decisions."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def create_request(self, user_id: UUID) -> AuthorRequestView:
        """Create a pending request; only anglers without a pending request may apply."""
        try:
            with self._database.session_factory() as session, session.begin():
                user = _lock_user(session, user_id)

                if user.role != UserRole.ANGLER:
                    raise AuthorRequestNotAllowedError("User already has an elevated role.")

                pending = session.scalar(
                    select(AuthorRequest.id).where(
                        AuthorRequest.user_id == user_id,
                        AuthorRequest.status == AuthorRequestStatus.PENDING.value,
                    )
                )

                if pending is not None:
                    raise AuthorRequestPendingError("A request is already pending.")

                request = AuthorRequest(user_id=user_id)
                session.add(request)
                session.flush()
                session.refresh(request)

                return _view(request, user)

        except IntegrityError as error:
            if PENDING_UNIQUE_INDEX in str(error.orig):
                raise AuthorRequestPendingError("A request is already pending.") from None

            raise

    def latest_for_user(self, user_id: UUID) -> AuthorRequestView | None:
        """Return the user's most recent request, if any."""
        statement = (
            _joined()
            .where(AuthorRequest.user_id == user_id)
            .order_by(AuthorRequest.created_at.desc(), AuthorRequest.id.desc())
            .limit(1)
        )

        with self._database.session_factory() as session, session.begin():
            row = session.execute(statement).tuples().one_or_none()

        return None if row is None else _view(*row)

    def list_requests(self, status: AuthorRequestStatus | None = None) -> list[AuthorRequestView]:
        """Return requests, oldest first, optionally limited to one status."""
        statement = _joined().order_by(AuthorRequest.created_at, AuthorRequest.id)

        if status is not None:
            statement = statement.where(AuthorRequest.status == status.value)

        with self._database.session_factory() as session, session.begin():
            rows = session.execute(statement).tuples().all()

        return [_view(request, user) for request, user in rows]

    def decide(
        self,
        request_id: UUID,
        admin_id: UUID,
        decision: AuthorRequestDecision,
    ) -> AuthorRequestView:
        """Approve or reject a pending request; approval grants the author role."""
        with self._database.session_factory() as session, session.begin():
            user_id = session.scalar(
                select(AuthorRequest.user_id).where(AuthorRequest.id == request_id)
            )

            if user_id is None:
                raise AuthorRequestNotFoundError("Author request does not exist.")

            # Lock the user before the request, in the same order as create_request.
            user = _lock_user(session, user_id)
            request = session.scalar(
                select(AuthorRequest).where(AuthorRequest.id == request_id).with_for_update()
            )

            if request is None:
                raise AuthorRequestNotFoundError("Author request does not exist.")

            if request.status != AuthorRequestStatus.PENDING:
                raise AuthorRequestAlreadyDecidedError("Author request is already decided.")

            if decision.decision is Decision.APPROVE:
                request.status = AuthorRequestStatus.APPROVED.value

                if user.role == UserRole.ANGLER:
                    user.role = UserRole.AUTHOR.value
            else:
                request.status = AuthorRequestStatus.REJECTED.value
                request.rejection_reason = decision.reason

            request.decided_by = admin_id
            request.decided_at = datetime.now(UTC)

            session.flush()
            session.refresh(request)

            return _view(request, user)
