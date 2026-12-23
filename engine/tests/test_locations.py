"""Fishing location API tests."""

import json
from datetime import UTC, datetime
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from flask import Flask
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine.models.location import Location
from ctc_engine.models.user import UserRole
from ctc_engine.routes.locations import locations
from ctc_engine.services.authentication import AuthenticatedUser
from ctc_engine.services.locations import InvalidLocationError, validate

DATA: dict[str, object] = {
    "name": "Dunav",
    "latitude": 45,
    "longitude": 19,
    "water_type": "reka",
    "target_fish": ["som"],
    "season": "leto",
    "time_of_day": "jutro",
    "duration_minutes": 90,
    "angler_count": 2,
    "difficulty": "beginner",
    "equipment": "stap",
    "bait": "glista",
    "technique": "dubinski",
    "tags": [],
}
URL = "/api/locations"


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("latitude", 91),
        ("longitude", -181),
        ("latitude", True),
        ("name", " "),
        ("duration_minutes", 0),
        ("angler_count", False),
        ("target_fish", []),
        ("difficulty", "other"),
        ("author_id", "fake"),
        ("bait", "\x00"),
    ],
)
def test_invalid_fields(field: str, bad: object) -> None:
    with pytest.raises(InvalidLocationError):
        validate({**DATA, field: bad})


def test_required_and_partial() -> None:
    with pytest.raises(InvalidLocationError):
        validate({"name": "Dunav"})
    assert validate({"latitude": -90, "longitude": 180}, True) == {
        "latitude": -90,
        "longitude": 180,
    }


def test_routes() -> None:
    app = Flask(__name__)
    app.register_blueprint(locations)
    client = app.test_client()
    assert client.get(URL).status_code == 401
    client.environ_base["HTTP_AUTHORIZATION"] = "Bearer example"
    actor = AuthenticatedUser(uuid4(), UserRole.AUTHOR, uuid4(), 9999999999)
    now = datetime.now(UTC)
    row = Location(**DATA, id=uuid4(), author_id=actor.user_id, created_at=now, updated_at=now)
    path = f"{URL}/{row.id}"
    with (
        patch("ctc_engine.auth_middleware.get_authentication_service") as auth,
        patch("ctc_engine.services.locations.get_database") as database,
    ):
        authenticate = auth.return_value.authenticate
        authenticate.return_value = AuthenticatedUser(uuid4(), UserRole.ANGLER, uuid4(), 9999999999)
        assert client.post(URL, json=DATA).status_code == 403
        authenticate.return_value = actor
        factory = database.return_value.session_factory
        session = factory.begin.return_value.__enter__.return_value
        reader = factory.return_value.__enter__.return_value
        reader.scalars.return_value = [row]
        assert client.get(URL).get_json()["locations"][0]["name"] == "Dunav"
        reader.get.return_value = None
        assert client.get(path).status_code == 404
        reader.get.return_value = row
        assert client.get(path).status_code == 200
        assert client.post(URL, json={}).status_code == 400

        def populate(item: Location) -> None:
            item.id = row.id
            item.created_at = item.updated_at = now

        session.add.side_effect = populate
        assert client.post(URL, json=DATA).status_code == 201
        session.get.return_value = None
        assert client.delete(path).status_code == 404
        session.get.return_value = row
        row.author_id = uuid4()
        assert client.patch(path, json={"name": "X"}).status_code == 403
        assert client.delete(path).status_code == 403
        session.delete.assert_not_called()
        row.author_id = actor.user_id
        assert client.patch(path, json={"name": "Tisa"}).get_json()["name"] == "Tisa"
        assert client.delete(path).get_json() == {"deleted": True}
        session.delete.assert_called_once_with(row)
        reader.get.side_effect = SQLAlchemyError()
        assert client.get(path).status_code == 503


def test_image_lifecycle() -> None:
    app = Flask(__name__)
    app.register_blueprint(locations)
    client = app.test_client()
    owner = AuthenticatedUser(uuid4(), UserRole.AUTHOR, uuid4(), 9999999999)
    now = datetime.now(UTC)
    row = Location(**DATA, id=uuid4(), author_id=owner.user_id, created_at=now, updated_at=now)
    path = f"{URL}/{row.id}"
    image = path + "/image"
    assert client.get(image).status_code == 401
    client.environ_base["HTTP_AUTHORIZATION"] = "Bearer example"
    with (
        patch("ctc_engine.auth_middleware.get_authentication_service") as auth,
        patch("ctc_engine.services.locations.get_database") as database,
    ):
        auth.return_value.authenticate.return_value = owner
        factory = database.return_value.session_factory
        factory.begin.return_value.__enter__.return_value.get.return_value = row
        factory.return_value.__enter__.return_value.get.return_value = row
        payload = json.dumps({"name": "Dunav"})

        def upload(data: bytes) -> int:
            return client.patch(
                path, data={"payload": payload, "image": (BytesIO(data), "a.png")}
            ).status_code

        assert client.get(image).status_code == 404
        assert upload(b"bad") == 415
        assert upload(b"x" * 1048577) == 413
        png = b"\x89PNG\r\n\x1a\n"
        assert upload(png) == 200
        key = row.image_key
        assert key and client.get(image).data == png
        assert upload(png + b"2") == 200
        assert key != row.image_key
        assert client.patch(path, json={"name": "Sava"}).status_code == 200
        assert client.get(image).data == png + b"2"
        row.author_id = uuid4()
        assert upload(png) == 403
        removal = {"payload": payload, "remove_image": "true"}
        assert (
            client.patch(path, data=removal, content_type="multipart/form-data").status_code == 403
        )
        assert client.get(image).data == png + b"2"
        row.author_id = owner.user_id
        assert (
            client.patch(path, data=removal, content_type="multipart/form-data").status_code == 200
        )
        assert client.get(image).status_code == 404
