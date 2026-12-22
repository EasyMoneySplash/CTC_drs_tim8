"""Tests for profile update and profile image validation."""

from datetime import date

import pytest

from ctc_engine.services.profile_images import (
    MAX_PROFILE_IMAGE_BYTES,
    detect_image_type,
    validate_profile_image,
)
from ctc_engine.services.user_validation import (
    ProfileUpdate,
    parse_profile_field,
    parse_profile_update,
)

pytestmark = pytest.mark.unit

TODAY = date(2026, 12, 22)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 8


def test_full_profile_update() -> None:
    update = parse_profile_update(
        {
            "first_name": " Mika ",
            "last_name": "Mikić",
            "email": " Mika@Example.com ",
            "date_of_birth": "1999-01-31",
            "gender": "female",
            "country": "Srbija",
            "street": "Zmaj Jovina",
            "street_number": "3",
        },
        TODAY,
    )

    assert update == ProfileUpdate(
        changes={
            "first_name": "Mika",
            "last_name": "Mikić",
            "email": "mika@example.com",
            "date_of_birth": date(1999, 1, 31),
            "gender": "female",
            "country": "Srbija",
            "street": "Zmaj Jovina",
            "street_number": "3",
        }
    )


def test_partial_profile_update() -> None:
    assert parse_profile_update({"country": "Hrvatska"}, TODAY) == ProfileUpdate(
        changes={"country": "Hrvatska"}
    )


def test_profile_update_uses_current_date_by_default() -> None:
    assert parse_profile_update({"date_of_birth": "2000-01-01"}) is not None


def test_password_change() -> None:
    update = parse_profile_update(
        {"current_password": "OldPassword1", "new_password": "NewPassword1"},
        TODAY,
    )

    assert update is not None
    assert update.changes == {}
    assert update.new_password == "NewPassword1"
    assert update.current_password == "OldPassword1"
    assert "Password1" not in repr(update)


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"role": "admin"},
        {"first_name": "Mika", "role": "admin"},
        {"password_hash": "x"},
        {"profile_image_key": "x"},
        {"first_name": ""},
        {"email": "not-an-email"},
        {"date_of_birth": "2999-01-01"},
        {"gender": "unknown"},
        {"street_number": 12},
        {"new_password": "NewPassword1"},
        {"current_password": "OldPassword1"},
        {"current_password": "OldPassword1", "new_password": "short"},
        {"current_password": "", "new_password": "NewPassword1"},
        {"current_password": 123, "new_password": "NewPassword1"},
        {"current_password": "a" * 1025, "new_password": "NewPassword1"},
    ],
)
def test_invalid_profile_update(payload: object) -> None:
    assert parse_profile_update(payload, TODAY) is None


def test_unknown_profile_field() -> None:
    assert parse_profile_field("role", "admin", TODAY) is None


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (PNG, "image/png"),
        (JPEG, "image/jpeg"),
        (WEBP, "image/webp"),
        (b"GIF89a", None),
        (b"RIFF", None),
        (b"", None),
    ],
)
def test_detect_image_type(data: bytes, expected: str | None) -> None:
    assert detect_image_type(data) == expected


@pytest.mark.parametrize(
    ("content_type", "data", "expected"),
    [
        ("image/png", PNG, "image/png"),
        ("IMAGE/JPEG; charset=binary", JPEG, "image/jpeg"),
        ("image/webp", WEBP, "image/webp"),
        (None, PNG, None),
        ("image/gif", b"GIF89a", None),
        ("image/png", JPEG, None),
        ("image/png", b"", None),
        ("image/png", PNG + b"\x00" * MAX_PROFILE_IMAGE_BYTES, None),
    ],
)
def test_validate_profile_image(
    content_type: str | None,
    data: bytes,
    expected: str | None,
) -> None:
    assert validate_profile_image(content_type, data) == expected
