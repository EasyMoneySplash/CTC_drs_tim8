"""Tests for user administration business logic."""

from datetime import date
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.models.user import User, UserRole
from ctc_engine.services.admin_service import AdminAccountProtectedError, AdminService
from ctc_engine.services.profile_service import UserNotFoundError

pytestmark = pytest.mark.unit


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
        profile_image_key=None,
        role=role.value,
    )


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
def service(database: MagicMock) -> AdminService:
    return AdminService(database)


def test_list_users(service: AdminService, session: MagicMock) -> None:
    accounts = [make_user(), make_user(UserRole.ADMIN)]
    session.scalars.return_value = iter(accounts)

    assert service.list_users() == accounts

    statement = str(session.scalars.call_args.args[0])

    assert "ORDER BY public.users.created_at, public.users.id" in statement


def test_delete_user(service: AdminService, session: MagicMock) -> None:
    account = make_user(UserRole.AUTHOR)
    session.scalar.return_value = account

    service.delete_user(account.id)

    session.delete.assert_called_once_with(account)
    assert "FOR UPDATE" in str(session.scalar.call_args.args[0])


def test_delete_missing_user(service: AdminService, session: MagicMock) -> None:
    session.scalar.return_value = None

    with pytest.raises(UserNotFoundError):
        service.delete_user(uuid4())

    session.delete.assert_not_called()


def test_delete_admin_is_rejected(service: AdminService, session: MagicMock) -> None:
    account = make_user(UserRole.ADMIN)
    session.scalar.return_value = account

    with pytest.raises(AdminAccountProtectedError):
        service.delete_user(account.id)

    session.delete.assert_not_called()


def test_promote_to_admin(service: AdminService, session: MagicMock) -> None:
    account = make_user()
    session.scalar.return_value = account

    result = service.promote_to_admin("pera@example.com")

    assert result is account
    assert account.role == "admin"
    session.flush.assert_called_once()
    session.refresh.assert_called_once_with(account)


def test_promote_missing_user(service: AdminService, session: MagicMock) -> None:
    session.scalar.return_value = None

    with pytest.raises(UserNotFoundError):
        service.promote_to_admin("nobody@example.com")


def test_database_unavailable(service: AdminService, session: MagicMock) -> None:
    session.scalars.side_effect = SQLAlchemyError("Database unavailable.")

    with pytest.raises(SQLAlchemyError):
        service.list_users()
