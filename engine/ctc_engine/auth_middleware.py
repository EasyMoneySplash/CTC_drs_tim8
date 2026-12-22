"""Shared Flask authentication middleware."""

from collections.abc import Callable
from functools import wraps

from flask import Response, current_app, g, request
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine.api_errors import api_error
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.redis_store import get_redis_store
from ctc_engine.services.authentication import (
    AuthenticatedUser,
    AuthenticationError,
    AuthenticationService,
)
from ctc_engine.services.jwt_service import derive_signing_key

MAX_ACCESS_TOKEN_LENGTH = 4096


def get_authentication_service() -> AuthenticationService:
    """Create the authentication service for the current application."""
    settings = current_app.extensions.get("ctc_settings")

    if not isinstance(settings, Settings):
        raise RuntimeError("Application settings are not initialized.")

    return AuthenticationService(
        database=get_database(),
        redis_client=get_redis_store().client,
        signing_key=derive_signing_key(settings.flask_secret_key),
    )


def read_bearer_token(header: str | None) -> str:
    """Extract an access token from the Authorization header."""
    if header is None:
        raise AuthenticationError("Authorization header is missing.")

    parts = header.split()

    if len(parts) != 2 or parts[0].lower() != "bearer" or len(parts[1]) > MAX_ACCESS_TOKEN_LENGTH:
        raise AuthenticationError("Invalid authorization header.")

    return parts[1]


def get_authenticated_user() -> AuthenticatedUser:
    """Return the authenticated identity for the current request."""
    identity: object = g.get("ctc_authenticated_user")

    if not isinstance(identity, AuthenticatedUser):
        raise RuntimeError("Authenticated user is not available.")

    return identity


def require_auth[**P, R](
    view: Callable[P, R],
) -> Callable[P, R | tuple[Response, int]]:
    """Protect a Flask route with access token authentication."""

    @wraps(view)
    def wrapped(
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> R | tuple[Response, int]:
        try:
            token = read_bearer_token(request.headers.get("Authorization"))

            identity = get_authentication_service().authenticate(token)

        except AuthenticationError:
            response, status = api_error(
                "unauthorized",
                "Valid authentication is required.",
                401,
            )
            response.headers["WWW-Authenticate"] = 'Bearer realm="ctc"'

            return response, status

        except (SQLAlchemyError, RedisError):
            return api_error(
                "service_unavailable",
                "Authentication service is temporarily unavailable.",
                503,
            )

        g.ctc_authenticated_user = identity

        try:
            return view(*args, **kwargs)
        finally:
            g.pop("ctc_authenticated_user", None)

    return wrapped
