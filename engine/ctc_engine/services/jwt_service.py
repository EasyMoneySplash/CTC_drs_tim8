"""JWT access token creation and validation."""

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

import jwt

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "ctc-engine"
JWT_AUDIENCE = "ctc-api"
JWT_TYPE = "ctc-access+jwt"
ACCESS_TOKEN_TTL_SECONDS = 3600


class InvalidAccessTokenError(ValueError):
    """Raised when an access token is invalid or expired."""


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: UUID
    token_id: UUID
    issued_at: int
    expires_at: int


def derive_signing_key(flask_secret_key: str) -> bytes:
    """Derive a separate JWT signing key from the existing secret."""
    key_material = bytes.fromhex(flask_secret_key)

    if len(key_material) != 32:
        raise ValueError("Invalid key material length.")

    return hmac.digest(
        key_material,
        b"ctc:jwt:hs256:v1\x01",
        "sha256",
    )


def create_access_token(
    user_id: UUID,
    signing_key: bytes,
) -> str:
    """Create a signed JWT access token."""
    now = int(datetime.now(UTC).timestamp())

    payload = {
        "sub": str(user_id),
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + ACCESS_TOKEN_TTL_SECONDS,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
    }

    return jwt.encode(
        payload,
        signing_key,
        algorithm=JWT_ALGORITHM,
        headers={"typ": JWT_TYPE},
    )


def _parse_uuid(value: object) -> UUID:
    """Convert a UUID claim into a typed identifier."""
    if not isinstance(value, str):
        raise ValueError("Invalid UUID claim.")

    return UUID(value)


def _parse_timestamp(value: object) -> int:
    """Validate an integer timestamp claim."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("Invalid timestamp claim.")

    return value


def decode_access_token(
    token: str,
    signing_key: bytes,
) -> AccessTokenClaims:
    """Verify and decode a signed JWT access token."""
    try:
        result = jwt.decode_complete(
            token,
            signing_key,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={
                "require": ["sub", "jti", "iat", "exp", "iss", "aud"],
                "strict_aud": True,
            },
        )

        header: dict[str, object] = result["header"]
        payload: dict[str, object] = result["payload"]

        if header.get("typ") != JWT_TYPE:
            raise ValueError("Invalid JWT type.")

        return AccessTokenClaims(
            user_id=_parse_uuid(payload["sub"]),
            token_id=_parse_uuid(payload["jti"]),
            issued_at=_parse_timestamp(payload["iat"]),
            expires_at=_parse_timestamp(payload["exp"]),
        )

    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError):
        raise InvalidAccessTokenError("Invalid or expired access token.") from None
