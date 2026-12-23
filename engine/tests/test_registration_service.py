from datetime import date
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.models.user import User, UserRole
from ctc_engine.services.passwords import verify_password
from ctc_engine.services.registration_service import (
    EmailAlreadyRegisteredError,
    RegistrationService,
)
from ctc_engine.services.user_validation import RegistrationData

pytestmark = pytest.mark.unit

PASSWORD = "ExamplePassword123!"

DATA = RegistrationData(
    first_name="Pera",
    last_name="Perić",
    email="pera@example.com",
    password=PASSWORD,
    date_of_birth=date(2000, 5, 17),
    gender="male",
    country="Srbija",
    street="Bulevar oslobođenja",
    street_number="12a",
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
def service(database: MagicMock) -> RegistrationService:
    return RegistrationService(database)


def test_successful_registration(
    service: RegistrationService,
    session: MagicMock,
) -> None:
    user = service.register(DATA)

    session.add.assert_called_once_with(user)
    session.flush.assert_called_once()
    session.refresh.assert_called_once_with(user)

    assert isinstance(user, User)
    assert user.email == "pera@example.com"
    assert user.first_name == "Pera"
    assert user.date_of_birth == date(2000, 5, 17)
    assert user.role == UserRole.ANGLER.value


def test_password_is_hashed(service: RegistrationService) -> None:
    user = service.register(DATA)

    assert user.password_hash != PASSWORD
    assert verify_password(PASSWORD, user.password_hash)


def test_duplicate_email(
    service: RegistrationService,
    session: MagicMock,
) -> None:
    session.flush.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception('duplicate key value violates unique constraint "uq_users_email"'),
    )

    with pytest.raises(EmailAlreadyRegisteredError):
        service.register(DATA)


def test_other_integrity_error(
    service: RegistrationService,
    session: MagicMock,
) -> None:
    session.flush.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception('violates check constraint "ck_users_role"'),
    )

    with pytest.raises(IntegrityError):
        service.register(DATA)


def test_database_unavailable(
    service: RegistrationService,
    session: MagicMock,
) -> None:
    session.flush.side_effect = SQLAlchemyError("Database unavailable.")

    with pytest.raises(SQLAlchemyError):
        service.register(DATA)
