"""User profile business logic."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ctc_engine.database import Database
from ctc_engine.models.profile_image import ProfileImage
from ctc_engine.models.user import User
from ctc_engine.services.passwords import hash_password, verify_password
from ctc_engine.services.registration_service import (
    EMAIL_UNIQUE_CONSTRAINT,
    EmailAlreadyRegisteredError,
)
from ctc_engine.services.user_validation import ProfileUpdate


class UserNotFoundError(RuntimeError):
    """Raised when the requested user account does not exist."""


class InvalidCurrentPasswordError(RuntimeError):
    """Raised when the current password does not match."""


@dataclass(frozen=True, slots=True)
class StoredImage:
    content_type: str
    data: bytes


def _load_user(session: Session, user_id: UUID) -> User:
    user = session.get(User, user_id)

    if user is None:
        raise UserNotFoundError("User does not exist.")

    return user


class ProfileService:
    """Read and change the authenticated user's own profile."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def get_profile(self, user_id: UUID) -> User:
        """Return the user's current profile."""
        with self._database.session_factory() as session, session.begin():
            return _load_user(session, user_id)

    def update_profile(self, user_id: UUID, update: ProfileUpdate) -> User:
        """Apply validated profile changes in one transaction."""
        try:
            with self._database.session_factory() as session, session.begin():
                user = _load_user(session, user_id)

                if update.new_password is not None:
                    if update.current_password is None or not verify_password(
                        update.current_password,
                        user.password_hash,
                    ):
                        raise InvalidCurrentPasswordError("Current password is invalid.")

                    user.password_hash = hash_password(update.new_password)

                for name, value in update.changes.items():
                    setattr(user, name, value)

                session.flush()
                session.refresh(user)

        except IntegrityError as error:
            if EMAIL_UNIQUE_CONSTRAINT in str(error.orig):
                raise EmailAlreadyRegisteredError("Email is already registered.") from None

            raise

        return user

    def set_image(self, user_id: UUID, content_type: str, data: bytes) -> User:
        """Store or replace the user's profile image."""
        with self._database.session_factory() as session, session.begin():
            user = _load_user(session, user_id)
            image = session.get(ProfileImage, user_id)

            if image is None:
                image = ProfileImage(user_id=user_id)
                session.add(image)

            image.content_type = content_type
            image.data = data
            image.size_bytes = len(data)

            user.profile_image_key = uuid4().hex

            session.flush()
            session.refresh(user)

        return user

    def delete_image(self, user_id: UUID) -> User:
        """Remove the user's profile image."""
        with self._database.session_factory() as session, session.begin():
            user = _load_user(session, user_id)
            image = session.get(ProfileImage, user_id)

            if image is not None:
                session.delete(image)

            user.profile_image_key = None

            session.flush()
            session.refresh(user)

        return user

    def get_image(self, user_id: UUID) -> StoredImage | None:
        """Return a stored profile image, if the user has one."""
        statement = select(ProfileImage.content_type, ProfileImage.data).where(
            ProfileImage.user_id == user_id
        )

        with self._database.session_factory() as session, session.begin():
            row = session.execute(statement).tuples().one_or_none()

        if row is None:
            return None

        return StoredImage(content_type=row[0], data=row[1])
