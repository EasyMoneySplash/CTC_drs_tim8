"""Validation and transactional access to fishing locations."""

from uuid import UUID, uuid4

from sqlalchemy import select

from ctc_engine.database import get_database
from ctc_engine.models.location import Location
from ctc_engine.models.user import UserRole
from ctc_engine.services.authentication import AuthenticatedUser

TEXT = {
    "name": 160,
    "water_type": 60,
    "season": 100,
    "time_of_day": 100,
    "difficulty": 16,
    "equipment": 4000,
    "bait": 4000,
    "technique": 4000,
}
REQUIRED = set(TEXT) | {"latitude", "longitude", "duration_minutes", "angler_count", "target_fish"}


class InvalidLocationError(ValueError):
    pass


class MissingLocationError(LookupError):
    pass


def clean_text(value: object, limit: int, field: str) -> str:
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit or "\x00" in value:
        raise InvalidLocationError(field)
    try:
        value.encode()
    except UnicodeError as exc:
        raise InvalidLocationError(field) from exc
    return value.strip()


def validate(data: object, partial: bool = False) -> dict[str, object]:
    if not isinstance(data, dict) or not data or data.keys() - REQUIRED - {"tags"}:
        raise InvalidLocationError("payload")
    if not partial and REQUIRED - data.keys():
        raise InvalidLocationError(min(REQUIRED - data.keys()))
    result: dict[str, object] = {}
    for key, value in data.items():
        if key in TEXT:
            value = clean_text(value, TEXT[key], key)
            if key == "difficulty" and value not in ("beginner", "intermediate", "advanced"):
                raise InvalidLocationError(key)
        elif key in ("target_fish", "tags"):
            if not isinstance(value, list) or (key == "target_fish" and not value):
                raise InvalidLocationError(key)
            value = list(dict.fromkeys(clean_text(item, 80, key) for item in value))
        elif key in ("latitude", "longitude"):
            limit = 90 if key == "latitude" else 180
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not -limit <= value <= limit
            ):
                raise InvalidLocationError(key)
        elif isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 2147483647:
            raise InvalidLocationError(key)
        result[key] = value
    return result


def serialize(row: Location) -> dict[str, object]:
    return {
        **{k: getattr(row, k) for k in REQUIRED | {"tags"}},
        "id": str(row.id),
        "image_key": row.image_key,
        "author_id": str(row.author_id),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def read_locations(location_id: UUID | None) -> dict[str, object]:
    with get_database().session_factory() as session:
        if location_id is None:
            query = select(Location).order_by(Location.created_at.desc(), Location.id)
            return {"locations": [serialize(item) for item in session.scalars(query)]}
        row = session.get(Location, location_id)
        if row is None:
            raise MissingLocationError
        return serialize(row)


def write_location(
    actor: AuthenticatedUser,
    location_id: UUID | None,
    data: object,
    *,
    delete: bool = False,
    image: tuple[str, bytes] | None = None,
    remove_image: bool = False,
) -> dict[str, object]:
    if actor.role != UserRole.AUTHOR:
        raise PermissionError
    with get_database().session_factory.begin() as session:
        if location_id is None:
            row = Location(author_id=actor.user_id, **validate(data))
            session.add(row)
        else:
            existing = session.get(Location, location_id, with_for_update=True)
            if existing is None:
                raise MissingLocationError
            if existing.author_id != actor.user_id:
                raise PermissionError
            if delete:
                session.delete(existing)
                return {"deleted": True}
            row = existing
            for key, value in validate(data, partial=True).items():
                setattr(row, key, value)
        if image is not None:
            row.image_type, row.image_data = image
            row.image_key = uuid4().hex
        elif remove_image:
            row.image_type = row.image_data = row.image_key = None
        session.flush()
        return serialize(row)


def read_image(location_id: UUID) -> tuple[str, bytes]:
    with get_database().session_factory() as session:
        row = session.get(Location, location_id)
        if row is None or not row.image_type or not row.image_data:
            raise MissingLocationError
        return row.image_type, row.image_data
