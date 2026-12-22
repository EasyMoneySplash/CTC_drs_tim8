"""Tests for JWT access token creation and validation."""

from datetime import UTC, datetime
from uuid import uuid4

import jwt
import pytest

from ctc_engine.services.jwt_service import (
    ACCESS_TOKEN_TTL_SECONDS,
    JWT_ALGORITHM,
    JWT_AUDIENCE,
    JWT_ISSUER,
    JWT_TYPE,
    InvalidAccessTokenError,
    create_access_token,
    decode_access_token,
    derive_signing_key,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def signing_key() -> bytes:
    return derive_signing_key("a" * 64)


@pytest.fixture
def claims() -> dict[str, object]:
    now = int(datetime.now(UTC).timestamp())

    return {
        "sub": str(uuid4()),
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + ACCESS_TOKEN_TTL_SECONDS,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
    }


def sign_claims(
    claims: dict[str, object],
    signing_key: bytes,
) -> str:
    return jwt.encode(
        claims,
        signing_key,
        algorithm=JWT_ALGORITHM,
        headers={"typ": JWT_TYPE},
    )


def test_signing_key_derivation() -> None:
    first = derive_signing_key("a" * 64)
    second = derive_signing_key("a" * 64)

    assert len(first) == 32
    assert first == second
    assert first != derive_signing_key("b" * 64)


def test_invalid_key_length() -> None:
    with pytest.raises(ValueError):
        derive_signing_key("abcd")


def test_token_creation_and_validation(
    signing_key: bytes,
) -> None:
    user_id = uuid4()

    token = create_access_token(user_id, signing_key)
    decoded = decode_access_token(token, signing_key)

    assert decoded.user_id == user_id
    assert decoded.expires_at - decoded.issued_at == (ACCESS_TOKEN_TTL_SECONDS)


def test_tokens_have_unique_identifiers(
    signing_key: bytes,
) -> None:
    user_id = uuid4()

    first = decode_access_token(
        create_access_token(user_id, signing_key),
        signing_key,
    )
    second = decode_access_token(
        create_access_token(user_id, signing_key),
        signing_key,
    )

    assert first.token_id != second.token_id


def test_expired_token(
    signing_key: bytes,
    claims: dict[str, object],
) -> None:
    now = int(datetime.now(UTC).timestamp())

    claims["iat"] = now - 3601
    claims["exp"] = now - 1

    token = sign_claims(claims, signing_key)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, signing_key)


def test_wrong_signing_key(signing_key: bytes) -> None:
    token = create_access_token(uuid4(), signing_key)
    other_key = derive_signing_key("b" * 64)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, other_key)


def test_malformed_token(signing_key: bytes) -> None:
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token("invalid-token", signing_key)


def test_missing_claim(
    signing_key: bytes,
    claims: dict[str, object],
) -> None:
    del claims["jti"]

    token = sign_claims(claims, signing_key)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, signing_key)


def test_wrong_token_type(
    signing_key: bytes,
    claims: dict[str, object],
) -> None:
    token = jwt.encode(
        claims,
        signing_key,
        algorithm=JWT_ALGORITHM,
        headers={"typ": "other+jwt"},
    )

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, signing_key)


def test_wrong_algorithm(
    signing_key: bytes,
    claims: dict[str, object],
) -> None:
    token = jwt.encode(
        claims,
        signing_key * 2,
        algorithm="HS384",
        headers={"typ": JWT_TYPE},
    )

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, signing_key)


@pytest.mark.parametrize(
    ("claim", "value"),
    [
        ("sub", "invalid-uuid"),
        ("jti", "invalid-uuid"),
        ("iss", "another-service"),
        ("aud", "another-api"),
        ("iat", "0"),
        ("iat", True),
        ("exp", "9999999999"),
    ],
)
def test_invalid_claim(
    signing_key: bytes,
    claims: dict[str, object],
    claim: str,
    value: object,
) -> None:
    claims[claim] = value

    token = sign_claims(claims, signing_key)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, signing_key)
