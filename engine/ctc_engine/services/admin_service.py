"""User administration business logic."""

from uuid import UUID

from sqlalchemy import select

from ctc_engine.database import Database
from ctc_engine.models.user import User, UserRole
from ctc_engine.services.profile_service import UserNotFoundError


class AdminAccountProtectedError(RuntimeError):
    """Raised when an administrator account would be deleted."""


class AdminService:
    """List, delete and promote user accounts."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def list_users(self) -> list[User]:
        """Return all user accounts, oldest first."""
        statement = select(User).order_by(User.created_at, User.id)

        with self._database.session_factory() as session, session.begin():
            return list(session.scalars(statement))

    def delete_user(self, user_id: UUID) -> None:
        """Delete a non-administrator account together with its profile data."""
        statement = select(User).where(User.id == user_id).with_for_update()

        with self._database.session_factory() as session, session.begin():
            user = session.scalar(statement)

            if user is None:
                raise UserNotFoundError("User does not exist.")

            if user.role == UserRole.ADMIN:
                raise AdminAccountProtectedError("Administrator accounts cannot be deleted.")

            session.delete(user)

    def promote_to_admin(self, email: str) -> User:
        """Give the administrator role to an existing account."""
        statement = select(User).where(User.email == email).with_for_update()

        with self._database.session_factory() as session, session.begin():
            user = session.scalar(statement)

            if user is None:
                raise UserNotFoundError("User does not exist.")

            user.role = UserRole.ADMIN.value

            session.flush()
            session.refresh(user)

        return user
