"""Tests for user profile business logic."""

from datetime import date
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.models.profile_image import ProfileImage
from ctc_engine.models.user import User
from ctc_engine.services.passwords import hash_password, verify_password
from ctc_engine.services.profile_service import (
    InvalidCurrentPasswordError,
    ProfileService,
    StoredImage,
    UserNotFoundError,
)
from ctc_engine.services.registration_service import EmailAlreadyRegisteredError
from ctc_engine.services.user_validation import ProfileUpdate

pytestmark = pytest.mark.unit

PASSWORD = "ExamplePassword123!"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


@pytest.fixture(scope="module")
def stored_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
def user_id() -> UUID:
    return uuid4()


@pytest.fixture
def user(user_id: UUID, stored_hash: str) -> User:
    return User(
        id=user_id,
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
        password_hash=stored_hash,
        date_of_birth=date(2000, 5, 17),
        gender="male",
        country="Srbija",
        street="Bulevar",
        street_number="12a",
        profile_image_key=None,
        role="angler",
    )


@pytest.fixture
def session(user: User) -> MagicMock:
    mock_session = MagicMock(spec=Session)

    def get(model: type[object], _key: UUID) -> object:
        return user if model is User else None

    mock_session.get.side_effect = get
    return mock_session


@pytest.fixture
def database(session: MagicMock) -> MagicMock:
    mock_database = MagicMock(spec=Database)

    mock_database.session_factory = MagicMock()
    mock_database.session_factory.return_value.__enter__.return_value = session

    return mock_database


@pytest.fixture
def service(database: MagicMock) -> ProfileService:
    return ProfileService(database)


def test_get_profile(service: ProfileService, user: User, user_id: UUID) -> None:
    assert service.get_profile(user_id) is user


def test_missing_user(service: ProfileService, session: MagicMock) -> None:
    session.get.side_effect = None
    session.get.return_value = None

    with pytest.raises(UserNotFoundError):
        service.get_profile(uuid4())


def test_update_profile_fields(
    service: ProfileService,
    session: MagicMock,
    user: User,
    user_id: UUID,
) -> None:
    result = service.update_profile(
        user_id,
        ProfileUpdate(changes={"first_name": "Mika", "date_of_birth": date(1999, 1, 1)}),
    )

    assert result is user
    assert user.first_name == "Mika"
    assert user.date_of_birth == date(1999, 1, 1)
    assert user.role == "angler"
    session.flush.assert_called_once()
    session.refresh.assert_called_once_with(user)


def test_change_password(service: ProfileService, user: User, user_id: UUID) -> None:
    service.update_profile(
        user_id,
        ProfileUpdate(changes={}, new_password="NewPassword1", current_password=PASSWORD),
    )

    assert verify_password("NewPassword1", user.password_hash)


@pytest.mark.parametrize("current_password", ["WrongPassword1", None])
def test_wrong_current_password(
    service: ProfileService,
    user: User,
    user_id: UUID,
    stored_hash: str,
    current_password: str | None,
) -> None:
    with pytest.raises(InvalidCurrentPasswordError):
        service.update_profile(
            user_id,
            ProfileUpdate(
                changes={"first_name": "Mika"},
                new_password="NewPassword1",
                current_password=current_password,
            ),
        )

    assert user.password_hash == stored_hash
    assert user.first_name == "Pera"


def test_duplicate_email(
    service: ProfileService,
    session: MagicMock,
    user_id: UUID,
) -> None:
    session.flush.side_effect = IntegrityError(
        "UPDATE",
        {},
        Exception('violates unique constraint "uq_users_email"'),
    )

    with pytest.raises(EmailAlreadyRegisteredError):
        service.update_profile(user_id, ProfileUpdate(changes={"email": "mika@example.com"}))


def test_other_integrity_error(
    service: ProfileService,
    session: MagicMock,
    user_id: UUID,
) -> None:
    session.flush.side_effect = IntegrityError("UPDATE", {}, Exception("other"))

    with pytest.raises(IntegrityError):
        service.update_profile(user_id, ProfileUpdate(changes={"country": "Hrvatska"}))


def test_set_new_image(
    service: ProfileService,
    session: MagicMock,
    user: User,
    user_id: UUID,
) -> None:
    result = service.set_image(user_id, "image/png", PNG)

    image = session.add.call_args.args[0]

    assert isinstance(image, ProfileImage)
    assert image.user_id == user_id
    assert image.content_type == "image/png"
    assert image.data == PNG
    assert image.size_bytes == len(PNG)
    assert result.profile_image_key is not None
    assert result is user


def test_replace_image(
    service: ProfileService,
    session: MagicMock,
    user: User,
    user_id: UUID,
) -> None:
    existing = ProfileImage(user_id=user_id, content_type="image/jpeg", data=b"x", size_bytes=1)
    user.profile_image_key = "old"
    session.get.side_effect = lambda model, _key: user if model is User else existing

    service.set_image(user_id, "image/png", PNG)

    session.add.assert_not_called()
    assert existing.content_type == "image/png"
    assert existing.data == PNG
    assert user.profile_image_key not in {None, "old"}


def test_delete_image(
    service: ProfileService,
    session: MagicMock,
    user: User,
    user_id: UUID,
) -> None:
    existing = ProfileImage(user_id=user_id, content_type="image/png", data=PNG, size_bytes=1)
    user.profile_image_key = "key"
    session.get.side_effect = lambda model, _key: user if model is User else existing

    service.delete_image(user_id)

    session.delete.assert_called_once_with(existing)
    assert user.profile_image_key is None


def test_delete_missing_image(
    service: ProfileService,
    session: MagicMock,
    user: User,
    user_id: UUID,
) -> None:
    service.delete_image(user_id)

    session.delete.assert_not_called()
    assert user.profile_image_key is None


def test_image_operations_require_user(service: ProfileService, session: MagicMock) -> None:
    session.get.side_effect = None
    session.get.return_value = None

    with pytest.raises(UserNotFoundError):
        service.set_image(uuid4(), "image/png", PNG)

    with pytest.raises(UserNotFoundError):
        service.delete_image(uuid4())


def test_get_image(service: ProfileService, session: MagicMock, user_id: UUID) -> None:
    session.execute.return_value.tuples.return_value.one_or_none.return_value = (
        "image/png",
        PNG,
    )

    assert service.get_image(user_id) == StoredImage(content_type="image/png", data=PNG)


def test_get_missing_image(service: ProfileService, session: MagicMock, user_id: UUID) -> None:
    session.execute.return_value.tuples.return_value.one_or_none.return_value = None

    assert service.get_image(user_id) is None


def test_database_unavailable(
    service: ProfileService,
    session: MagicMock,
    user_id: UUID,
) -> None:
    session.get.side_effect = SQLAlchemyError("Database unavailable.")

    with pytest.raises(SQLAlchemyError):
        service.get_profile(user_id)
