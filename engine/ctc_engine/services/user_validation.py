"""Server-side validation rules for user account data."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

MAX_NAME_LENGTH = 100
MAX_EMAIL_LENGTH = 254
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 1024
MAX_COUNTRY_LENGTH = 100
MAX_STREET_LENGTH = 200
MAX_STREET_NUMBER_LENGTH = 32

GENDERS = frozenset({"male", "female", "other"})
MIN_DATE_OF_BIRTH = date(1900, 1, 1)


PROFILE_FIELDS = (
    "first_name",
    "last_name",
    "email",
    "date_of_birth",
    "gender",
    "country",
    "street",
    "street_number",
)

type ProfileValue = str | date


@dataclass(frozen=True, slots=True)
class RegistrationData:
    first_name: str
    last_name: str
    email: str
    password: str = field(repr=False)
    date_of_birth: date
    gender: str
    country: str
    street: str
    street_number: str


def _is_encodable(value: str) -> bool:
    """Reject strings that cannot be stored as UTF-8."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False

    return True


def parse_text(value: object, max_length: int) -> str | None:
    """Validate a required, trimmed text field."""
    if not isinstance(value, str):
        return None

    value = value.strip()

    if not value or len(value) > max_length or "\x00" in value or not _is_encodable(value):
        return None

    return value


def parse_email(value: object) -> str | None:
    """Validate and normalize an email address."""
    email = parse_text(value, MAX_EMAIL_LENGTH)

    if email is None:
        return None

    email = email.lower()
    local, separator, domain = email.partition("@")

    if (
        not separator
        or not local
        or "@" in domain
        or "." not in domain
        or domain.startswith(".")
        or domain.endswith(".")
        or any(character.isspace() for character in email)
    ):
        return None

    return email


def parse_password(value: object) -> str | None:
    """Validate a new password without changing its content."""
    if (
        not isinstance(value, str)
        or len(value) < MIN_PASSWORD_LENGTH
        or len(value) > MAX_PASSWORD_LENGTH
        or "\x00" in value
        or not _is_encodable(value)
    ):
        return None

    return value


def parse_date_of_birth(value: object, today: date) -> date | None:
    """Validate an ISO date of birth (YYYY-MM-DD) that is not in the future."""
    if not isinstance(value, str) or len(value) != 10:
        return None

    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None

    if parsed < MIN_DATE_OF_BIRTH or parsed > today:
        return None

    return parsed


def parse_gender(value: object) -> str | None:
    """Validate gender against the agreed set of values."""
    if not isinstance(value, str) or value not in GENDERS:
        return None

    return value


def utc_today() -> date:
    """Return the current UTC date."""
    return datetime.now(UTC).date()


def parse_registration(
    payload: object,
    today: date | None = None,
) -> RegistrationData | None:
    """Validate the registration request body."""
    if not isinstance(payload, dict):
        return None

    first_name = parse_text(payload.get("first_name"), MAX_NAME_LENGTH)
    last_name = parse_text(payload.get("last_name"), MAX_NAME_LENGTH)
    email = parse_email(payload.get("email"))
    password = parse_password(payload.get("password"))
    date_of_birth = parse_date_of_birth(
        payload.get("date_of_birth"),
        utc_today() if today is None else today,
    )
    gender = parse_gender(payload.get("gender"))
    country = parse_text(payload.get("country"), MAX_COUNTRY_LENGTH)
    street = parse_text(payload.get("street"), MAX_STREET_LENGTH)
    street_number = parse_text(payload.get("street_number"), MAX_STREET_NUMBER_LENGTH)

    if (
        first_name is None
        or last_name is None
        or email is None
        or password is None
        or date_of_birth is None
        or gender is None
        or country is None
        or street is None
        or street_number is None
    ):
        return None

    return RegistrationData(
        first_name=first_name,
        last_name=last_name,
        email=email,
        password=password,
        date_of_birth=date_of_birth,
        gender=gender,
        country=country,
        street=street,
        street_number=street_number,
    )


@dataclass(frozen=True, slots=True)
class ProfileUpdate:
    changes: dict[str, ProfileValue]
    new_password: str | None = field(default=None, repr=False)
    current_password: str | None = field(default=None, repr=False)


def parse_profile_field(name: str, value: object, today: date) -> ProfileValue | None:
    """Validate one editable profile field."""
    match name:
        case "first_name" | "last_name":
            return parse_text(value, MAX_NAME_LENGTH)
        case "email":
            return parse_email(value)
        case "date_of_birth":
            return parse_date_of_birth(value, today)
        case "gender":
            return parse_gender(value)
        case "country":
            return parse_text(value, MAX_COUNTRY_LENGTH)
        case "street":
            return parse_text(value, MAX_STREET_LENGTH)
        case "street_number":
            return parse_text(value, MAX_STREET_NUMBER_LENGTH)
        case _:
            return None


def parse_profile_update(
    payload: object,
    today: date | None = None,
) -> ProfileUpdate | None:
    """Validate a partial profile update; role and unknown fields are rejected."""
    if not isinstance(payload, dict) or not payload:
        return None

    allowed = {*PROFILE_FIELDS, "new_password", "current_password"}

    if any(not isinstance(key, str) or key not in allowed for key in payload):
        return None

    current_day = utc_today() if today is None else today
    changes: dict[str, ProfileValue] = {}

    for name in PROFILE_FIELDS:
        if name not in payload:
            continue

        parsed = parse_profile_field(name, payload[name], current_day)

        if parsed is None:
            return None

        changes[name] = parsed

    new_password: str | None = None
    current_password: str | None = None

    if "new_password" in payload or "current_password" in payload:
        new_password = parse_password(payload.get("new_password"))
        raw_current: object = payload.get("current_password")

        if (
            new_password is None
            or not isinstance(raw_current, str)
            or not raw_current
            or len(raw_current) > MAX_PASSWORD_LENGTH
        ):
            return None

        current_password = raw_current

    return ProfileUpdate(
        changes=changes,
        new_password=new_password,
        current_password=current_password,
    )
