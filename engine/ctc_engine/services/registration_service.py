from sqlalchemy.exc import IntegrityError

from ctc_engine.database import Database
from ctc_engine.models.user import User, UserRole
from ctc_engine.services.passwords import hash_password
from ctc_engine.services.user_validation import RegistrationData

EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


class EmailAlreadyRegisteredError(RuntimeError):
    """Raised when an account with the same email already exists."""


class RegistrationService:
    """Create new user accounts."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def register(self, data: RegistrationData) -> User:
        """Create an account; the server always assigns the angler role."""
        user = User(
            first_name=data.first_name,
            last_name=data.last_name,
            email=data.email,
            password_hash=hash_password(data.password),
            date_of_birth=data.date_of_birth,
            gender=data.gender,
            country=data.country,
            street=data.street,
            street_number=data.street_number,
            role=UserRole.ANGLER.value,
        )

        try:
            with self._database.session_factory() as session, session.begin():
                session.add(user)
                session.flush()
                session.refresh(user)

        except IntegrityError as error:
            if EMAIL_UNIQUE_CONSTRAINT in str(error.orig):
                raise EmailAlreadyRegisteredError("Email is already registered.") from None

            raise

        return user
