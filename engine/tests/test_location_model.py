"""Location persistence contract."""

from sqlalchemy import inspect

from ctc_engine.models.location import Location
from ctc_engine.models.user import User


def test_location_owner_references_user() -> None:
    owner = inspect(Location).columns.author_id
    assert not owner.nullable
    assert owner.references(User.id.property.columns[0])


def test_location_requires_coordinates_and_fish() -> None:
    columns = inspect(Location).columns
    for field in ("latitude", "longitude", "target_fish"):
        assert not columns[field].nullable
    assert columns.image_key.nullable
