"""Authentication REST API endpoints."""

from flask import Blueprint, Response, current_app, jsonify, request
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

from ctc_engine.api_errors import api_error
from ctc_engine.auth_middleware import (
    get_authenticated_user,
    require_auth,
)
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.redis_store import get_redis_store
from ctc_engine.services.jwt_service import derive_signing_key
from ctc_engine.services.login_lockout import LoginLockout
from ctc_engine.services.login_service import (
    InvalidCredentialsError,
    LoginBlockedError,
    LoginService,
)
from ctc_engine.services.token_revocation import revoke_access_token

auth = Blueprint("auth", __name__, url_prefix="/api/auth")

MAX_EMAIL_LENGTH = 254
MAX_PASSWORD_LENGTH = 1024
MAX_LOGIN_BODY_BYTES = 16 * 1024


def get_login_service() -> LoginService:
    """Create a login service using existing application resources."""
    settings = current_app.extensions.get("ctc_settings")

    if not isinstance(settings, Settings):
        raise RuntimeError("Application settings are not initialized.")

    return LoginService(
        database=get_database(),
        lockout=LoginLockout(get_redis_store().client),
        signing_key=derive_signing_key(settings.flask_secret_key),
    )


def _parse_login_payload(
    payload: object,
) -> tuple[str, str] | None:
    """Validate the login request body."""
    if not isinstance(payload, dict):
        return None

    email: object = payload.get("email")
    password: object = payload.get("password")

    if not isinstance(email, str) or not isinstance(password, str):
        return None

    email = email.strip().lower()

    if (
        not email
        or len(email) > MAX_EMAIL_LENGTH
        or "\x00" in email
        or not password
        or len(password) > MAX_PASSWORD_LENGTH
    ):
        return None

    try:
        email.encode("utf-8")
        password.encode("utf-8")
    except UnicodeEncodeError:
        return None

    return email, password


@auth.post("/login")
def login() -> tuple[Response, int]:
    """Authenticate a user and return a JWT access token."""
    request.max_content_length = MAX_LOGIN_BODY_BYTES

    try:
        payload: object = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return api_error(
            "invalid_input",
            "Request body is too large.",
            413,
        )

    credentials = _parse_login_payload(payload)

    if credentials is None:
        return api_error(
            "invalid_input",
            "Valid email and password are required.",
            400,
        )

    email, password = credentials

    try:
        result = get_login_service().login(email, password)

    except InvalidCredentialsError:
        return api_error(
            "invalid_credentials",
            "Invalid email or password.",
            401,
        )

    except LoginBlockedError:
        return api_error(
            "login_blocked",
            "Login temporarily blocked. Try again later.",
            429,
        )

    except (SQLAlchemyError, RedisError):
        return api_error(
            "service_unavailable",
            "Authentication service is temporarily unavailable.",
            503,
        )

    response = jsonify(
        access_token=result.access_token,
        token_type="Bearer",  # nosec B106
        expires_in=result.expires_in,
    )

    response.headers["Cache-Control"] = "no-store"

    return response, 200


@auth.post("/logout")
@require_auth
def logout() -> tuple[Response, int]:
    """Revoke the authenticated user's current access token."""
    identity = get_authenticated_user()

    try:
        revoke_access_token(
            get_redis_store().client,
            identity.token_id,
            identity.expires_at,
        )

    except RedisError:
        return api_error(
            "service_unavailable",
            "Authentication service is temporarily unavailable.",
            503,
        )

    response = jsonify(
        message="Logged out successfully.",
    )

    response.headers["Cache-Control"] = "no-store"

    return response, 200
