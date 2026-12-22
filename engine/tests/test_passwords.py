"""Tests for password hashing and verification."""

import pytest

from ctc_engine.services.passwords import hash_password, verify_password

pytestmark = pytest.mark.unit

PASSWORD = "ExamplePassword123!"


@pytest.fixture(scope="module")
def stored_hash() -> str:
    return hash_password(PASSWORD)


def test_password_is_hashed(stored_hash: str) -> None:
    assert stored_hash != PASSWORD
    assert PASSWORD not in stored_hash
    assert stored_hash.startswith("scrypt:32768:8:3$")


def test_correct_password(stored_hash: str) -> None:
    assert verify_password(PASSWORD, stored_hash)


def test_incorrect_password(stored_hash: str) -> None:
    assert not verify_password("WrongPassword!", stored_hash)


def test_same_password_produces_different_hashes(
    stored_hash: str,
) -> None:
    second_hash = hash_password(PASSWORD)

    assert stored_hash != second_hash
    assert verify_password(PASSWORD, second_hash)


def test_password_preserves_whitespace_and_unicode() -> None:
    password = " Šifra123! "
    password_hash = hash_password(password)

    assert verify_password(password, password_hash)
    assert not verify_password(password.strip(), password_hash)


@pytest.mark.parametrize(
    "invalid_hash",
    ["", "not-a-hash", "unsupported$salt$hash"],
)
def test_invalid_hash(invalid_hash: str) -> None:
    assert not verify_password(PASSWORD, invalid_hash)
