from datetime import date

import pytest

from ctc_engine.services.user_validation import (
    RegistrationData,
    parse_date_of_birth,
    parse_email,
    parse_gender,
    parse_password,
    parse_registration,
    parse_text,
    utc_today,
)

pytestmark = pytest.mark.unit

TODAY = date(2026, 12, 22)


def valid_payload() -> dict[str, str]:
    return {
        "first_name": " Pera ",
        "last_name": "Perić",
        "email": " Pera@Example.com ",
        "password": "ExamplePassword123!",
        "date_of_birth": "2000-05-17",
        "gender": "male",
        "country": "Srbija",
        "street": "Bulevar oslobođenja",
        "street_number": "12a",
    }


def test_valid_registration() -> None:
    assert parse_registration(valid_payload(), TODAY) == RegistrationData(
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
        password="ExamplePassword123!",
        date_of_birth=date(2000, 5, 17),
        gender="male",
        country="Srbija",
        street="Bulevar oslobođenja",
        street_number="12a",
    )


def test_registration_uses_current_date_by_default() -> None:
    assert parse_registration(valid_payload()) is not None


def test_password_is_hidden_from_repr() -> None:
    data = parse_registration(valid_payload(), TODAY)

    assert data is not None
    assert "ExamplePassword123!" not in repr(data)


@pytest.mark.parametrize("payload", [None, [], "text", 123])
def test_registration_requires_object(payload: object) -> None:
    assert parse_registration(payload, TODAY) is None


@pytest.mark.parametrize(
    "field",
    [
        "first_name",
        "last_name",
        "email",
        "password",
        "date_of_birth",
        "gender",
        "country",
        "street",
        "street_number",
    ],
)
def test_registration_requires_every_field(field: str) -> None:
    payload = valid_payload()
    del payload[field]

    assert parse_registration(payload, TODAY) is None


def test_registration_ignores_role() -> None:
    payload = valid_payload()
    payload["role"] = "admin"

    data = parse_registration(payload, TODAY)

    assert data is not None
    assert not hasattr(data, "role")


@pytest.mark.parametrize(
    "value",
    [None, 123, "", "   ", "a" * 101, "Pe\x00ra", "\ud800"],
)
def test_invalid_text(value: object) -> None:
    assert parse_text(value, 100) is None


def test_text_is_trimmed() -> None:
    assert parse_text("  Novi Sad  ", 100) == "Novi Sad"


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "user",
        "user@",
        "@example.com",
        "user@example",
        "user@@example.com",
        "user@.example.com",
        "user@example.com.",
        "us er@example.com",
        "a" * 250 + "@example.com",
    ],
)
def test_invalid_email(value: object) -> None:
    assert parse_email(value) is None


def test_email_is_normalized() -> None:
    assert parse_email("  User@Example.COM ") == "user@example.com"


@pytest.mark.parametrize(
    "value",
    [None, 12345678, "short", "a" * 1025, "password\x00", "\ud800" * 8],
)
def test_invalid_password(value: object) -> None:
    assert parse_password(value) is None


def test_password_is_not_trimmed() -> None:
    assert parse_password(" Password1 ") == " Password1 "


@pytest.mark.parametrize(
    "value",
    [None, 20000517, "", "2000-5-17", "20000517", "2000-13-01", "1899-12-31", "2026-12-23"],
)
def test_invalid_date_of_birth(value: object) -> None:
    assert parse_date_of_birth(value, TODAY) is None


def test_date_of_birth_boundaries() -> None:
    assert parse_date_of_birth("1900-01-01", TODAY) == date(1900, 1, 1)
    assert parse_date_of_birth("2026-12-22", TODAY) == TODAY


@pytest.mark.parametrize("value", ["male", "female", "other"])
def test_valid_gender(value: str) -> None:
    assert parse_gender(value) == value


@pytest.mark.parametrize("value", [None, "", "Male", "unknown", 1])
def test_invalid_gender(value: object) -> None:
    assert parse_gender(value) is None


def test_utc_today() -> None:
    assert isinstance(utc_today(), date)
