"""Tests for author role request business logic."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.models.author_request import AuthorRequest, AuthorRequestStatus
from ctc_engine.models.user import User, UserRole
from ctc_engine.services.author_request_service import (
    AuthorRequestAlreadyDecidedError,
    AuthorRequestNotAllowedError,
    AuthorRequestNotFoundError,
    AuthorRequestPendingError,
    AuthorRequestService,
)
from ctc_engine.services.author_request_validation import AuthorRequestDecision, Decision
from ctc_engine.services.profile_service import UserNotFoundError

pytestmark = pytest.mark.unit

CREATED_AT = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)
APPROVE = AuthorRequestDecision(Decision.APPROVE)
REJECT = AuthorRequestDecision(Decision.REJECT, "Nedostaje iskustvo.")


def make_user(role: UserRole = UserRole.ANGLER) -> User:
    return User(
        id=uuid4(),
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
        password_hash="hash",
        date_of_birth=date(2000, 5, 17),
        gender="male",
        country="Srbija",
        street="Bulevar",
        street_number="12a",
        role=role.value,
    )


def make_request(user: User, status: str = "pending") -> AuthorRequest:
    return AuthorRequest(id=uuid4(), user_id=user.id, status=status, created_at=CREATED_AT)


@pytest.fixture
def session() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def database(session: MagicMock) -> MagicMock:
    mock_database = MagicMock(spec=Database)

    mock_database.session_factory = MagicMock()
    mock_database.session_factory.return_value.__enter__.return_value = session

    return mock_database


@pytest.fixture
def service(database: MagicMock) -> AuthorRequestService:
    return AuthorRequestService(database)


def test_create_request(service: AuthorRequestService, session: MagicMock) -> None:
    user = make_user()
    session.scalar.side_effect = [user, None]

    def refresh(request: AuthorRequest) -> None:
        request.id = uuid4()
        request.status = "pending"
        request.created_at = CREATED_AT

    session.refresh.side_effect = refresh

    view = service.create_request(user.id)

    created = session.add.call_args.args[0]

    assert isinstance(created, AuthorRequest)
    assert created.user_id == user.id
    assert view.status == "pending"
    assert view.email == "pera@example.com"
    assert "FOR UPDATE" in str(session.scalar.call_args_list[0].args[0])


@pytest.mark.parametrize("role", [UserRole.AUTHOR, UserRole.ADMIN])
def test_create_request_requires_angler(
    service: AuthorRequestService,
    session: MagicMock,
    role: UserRole,
) -> None:
    session.scalar.return_value = make_user(role)

    with pytest.raises(AuthorRequestNotAllowedError):
        service.create_request(uuid4())

    session.add.assert_not_called()


def test_create_request_while_pending(service: AuthorRequestService, session: MagicMock) -> None:
    session.scalar.side_effect = [make_user(), uuid4()]

    with pytest.raises(AuthorRequestPendingError):
        service.create_request(uuid4())

    session.add.assert_not_called()


def test_create_request_for_missing_user(
    service: AuthorRequestService,
    session: MagicMock,
) -> None:
    session.scalar.return_value = None

    with pytest.raises(UserNotFoundError):
        service.create_request(uuid4())


def test_concurrent_pending_request_hits_unique_index(
    service: AuthorRequestService,
    session: MagicMock,
) -> None:
    session.scalar.side_effect = [make_user(), None]
    session.flush.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception(
            'duplicate key value violates unique constraint "uq_author_requests_pending_user"'
        ),
    )

    with pytest.raises(AuthorRequestPendingError):
        service.create_request(uuid4())


def test_other_integrity_errors_propagate(
    service: AuthorRequestService,
    session: MagicMock,
) -> None:
    session.scalar.side_effect = [make_user(), None]
    session.flush.side_effect = IntegrityError("INSERT", {}, Exception("other"))

    with pytest.raises(IntegrityError):
        service.create_request(uuid4())


def test_latest_for_user(service: AuthorRequestService, session: MagicMock) -> None:
    user = make_user()
    request = make_request(user, "rejected")
    request.rejection_reason = "Razlog"
    session.execute.return_value.tuples.return_value.one_or_none.return_value = (request, user)

    view = service.latest_for_user(user.id)

    assert view is not None
    assert view.id == request.id
    assert view.rejection_reason == "Razlog"


def test_latest_for_user_without_requests(
    service: AuthorRequestService,
    session: MagicMock,
) -> None:
    session.execute.return_value.tuples.return_value.one_or_none.return_value = None

    assert service.latest_for_user(uuid4()) is None


def test_list_requests(service: AuthorRequestService, session: MagicMock) -> None:
    user = make_user()
    rows = [(make_request(user), user)]
    session.execute.return_value.tuples.return_value.all.return_value = rows

    views = service.list_requests()

    assert [view.user_id for view in views] == [user.id]
    assert "WHERE" not in str(session.execute.call_args.args[0])


def test_list_pending_requests(service: AuthorRequestService, session: MagicMock) -> None:
    session.execute.return_value.tuples.return_value.all.return_value = []

    assert service.list_requests(AuthorRequestStatus.PENDING) == []
    assert "WHERE public.author_requests.status" in str(session.execute.call_args.args[0])


def prepare_decision(session: MagicMock, user: User, request: AuthorRequest | None) -> None:
    session.scalar.side_effect = [user.id, user, request]


def test_approve_grants_author_role(service: AuthorRequestService, session: MagicMock) -> None:
    user = make_user()
    request = make_request(user)
    admin_id = uuid4()
    prepare_decision(session, user, request)

    view = service.decide(request.id, admin_id, APPROVE)

    assert user.role == "author"
    assert request.status == "approved"
    assert request.decided_by == admin_id
    assert request.decided_at is not None
    assert request.rejection_reason is None
    assert view.status == "approved"

    statements = [str(call.args[0]) for call in session.scalar.call_args_list]

    assert "FOR UPDATE" in statements[1]
    assert "FOR UPDATE" in statements[2]


def test_approve_keeps_higher_role(service: AuthorRequestService, session: MagicMock) -> None:
    user = make_user(UserRole.ADMIN)
    request = make_request(user)
    prepare_decision(session, user, request)

    service.decide(request.id, uuid4(), APPROVE)

    assert user.role == "admin"


def test_reject_records_reason(service: AuthorRequestService, session: MagicMock) -> None:
    user = make_user()
    request = make_request(user)
    prepare_decision(session, user, request)

    view = service.decide(request.id, uuid4(), REJECT)

    assert user.role == "angler"
    assert request.status == "rejected"
    assert view.rejection_reason == "Nedostaje iskustvo."


def test_decide_missing_request(service: AuthorRequestService, session: MagicMock) -> None:
    session.scalar.return_value = None

    with pytest.raises(AuthorRequestNotFoundError):
        service.decide(uuid4(), uuid4(), APPROVE)


def test_decide_request_deleted_meanwhile(
    service: AuthorRequestService,
    session: MagicMock,
) -> None:
    user = make_user()
    prepare_decision(session, user, None)

    with pytest.raises(AuthorRequestNotFoundError):
        service.decide(uuid4(), uuid4(), APPROVE)


@pytest.mark.parametrize("status", ["approved", "rejected"])
def test_decide_twice(service: AuthorRequestService, session: MagicMock, status: str) -> None:
    user = make_user()
    request = make_request(user, status)
    prepare_decision(session, user, request)

    with pytest.raises(AuthorRequestAlreadyDecidedError):
        service.decide(request.id, uuid4(), REJECT)

    assert request.status == status
    assert user.role == "angler"


def test_decide_for_deleted_user(service: AuthorRequestService, session: MagicMock) -> None:
    user_id: UUID = uuid4()
    session.scalar.side_effect = [user_id, None]

    with pytest.raises(UserNotFoundError):
        service.decide(uuid4(), uuid4(), APPROVE)


def test_database_unavailable(service: AuthorRequestService, session: MagicMock) -> None:
    session.execute.side_effect = SQLAlchemyError("Database unavailable.")

    with pytest.raises(SQLAlchemyError):
        service.list_requests()
