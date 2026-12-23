"""User management REST API endpoints."""

from uuid import UUID

from flask import Blueprint, Response, jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

from ctc_engine.api_errors import api_error
from ctc_engine.auth_middleware import get_authenticated_user, require_auth
from ctc_engine.database import get_database
from ctc_engine.models.user import User
from ctc_engine.services.author_request_service import (
    AuthorRequestNotAllowedError,
    AuthorRequestPendingError,
    AuthorRequestService,
)
from ctc_engine.services.profile_images import MAX_PROFILE_IMAGE_BYTES, validate_profile_image
from ctc_engine.services.profile_service import (
    InvalidCurrentPasswordError,
    ProfileService,
    UserNotFoundError,
)
from ctc_engine.services.public_author_request import public_author_request
from ctc_engine.services.public_user import public_user
from ctc_engine.services.registration_service import (
    EmailAlreadyRegisteredError,
    RegistrationService,
)
from ctc_engine.services.user_validation import parse_profile_update, parse_registration

users = Blueprint("users", __name__, url_prefix="/api")

MAX_REGISTRATION_BODY_BYTES = 16 * 1024
MAX_PROFILE_BODY_BYTES = 16 * 1024


def get_registration_service() -> RegistrationService:
    """Create a registration service using existing application resources."""
    return RegistrationService(get_database())


def get_profile_service() -> ProfileService:
    """Create a profile service using existing application resources."""
    return ProfileService(get_database())


def get_author_request_service() -> AuthorRequestService:
    """Create an author request service using existing application resources."""
    return AuthorRequestService(get_database())


def _user_response(user: User, status: int = 200) -> tuple[Response, int]:
    response = jsonify(public_user(user))
    response.headers["Cache-Control"] = "no-store"
    return response, status


def _service_unavailable() -> tuple[Response, int]:
    return api_error(
        "service_unavailable",
        "User service is temporarily unavailable.",
        503,
    )


def _user_not_found() -> tuple[Response, int]:
    return api_error("not_found", "User was not found.", 404)


def _read_json(max_bytes: int) -> tuple[object, bool]:
    """Read a JSON body; the flag is False when the body is too large."""
    request.max_content_length = max_bytes

    try:
        return request.get_json(silent=True), True
    except RequestEntityTooLarge:
        return None, False


@users.post("/auth/register")
def register() -> tuple[Response, int]:
    """Create a new user account with the angler role."""
    payload, within_limit = _read_json(MAX_REGISTRATION_BODY_BYTES)

    if not within_limit:
        return api_error("invalid_input", "Request body is too large.", 413)

    data = parse_registration(payload)

    if data is None:
        return api_error(
            "invalid_input",
            "Valid registration data is required.",
            400,
        )

    try:
        user = get_registration_service().register(data)

    except EmailAlreadyRegisteredError:
        return api_error(
            "email_taken",
            "An account with this email already exists.",
            409,
        )

    except SQLAlchemyError:
        return api_error(
            "service_unavailable",
            "Registration service is temporarily unavailable.",
            503,
        )

    return _user_response(user, 201)


@users.get("/users/me")
@require_auth
def get_my_profile() -> tuple[Response, int]:
    """Return the authenticated user's profile."""
    identity = get_authenticated_user()

    try:
        user = get_profile_service().get_profile(identity.user_id)
    except UserNotFoundError:
        return _user_not_found()
    except SQLAlchemyError:
        return _service_unavailable()

    return _user_response(user)


@users.patch("/users/me")
@require_auth
def update_my_profile() -> tuple[Response, int]:
    """Change the authenticated user's own profile data."""
    payload, within_limit = _read_json(MAX_PROFILE_BODY_BYTES)

    if not within_limit:
        return api_error("invalid_input", "Request body is too large.", 413)

    update = parse_profile_update(payload)

    if update is None:
        return api_error("invalid_input", "Valid profile data is required.", 400)

    identity = get_authenticated_user()

    try:
        user = get_profile_service().update_profile(identity.user_id, update)
    except InvalidCurrentPasswordError:
        return api_error(
            "invalid_current_password",
            "Current password is not correct.",
            403,
        )
    except EmailAlreadyRegisteredError:
        return api_error(
            "email_taken",
            "An account with this email already exists.",
            409,
        )
    except UserNotFoundError:
        return _user_not_found()
    except SQLAlchemyError:
        return _service_unavailable()

    return _user_response(user)


@users.put("/users/me/image")
@require_auth
def upload_my_image() -> tuple[Response, int]:
    """Store the authenticated user's profile image sent as the raw request body."""
    if request.content_length is not None and request.content_length > MAX_PROFILE_IMAGE_BYTES:
        return api_error("invalid_input", "Image is too large.", 413)

    request.max_content_length = MAX_PROFILE_IMAGE_BYTES

    try:
        data = request.get_data(cache=False)
    except RequestEntityTooLarge:
        return api_error("invalid_input", "Image is too large.", 413)

    content_type = validate_profile_image(request.mimetype or None, data)

    if content_type is None:
        return api_error(
            "invalid_image",
            "A PNG, JPEG or WEBP image up to 1 MB is required.",
            415,
        )

    identity = get_authenticated_user()

    try:
        user = get_profile_service().set_image(identity.user_id, content_type, data)
    except UserNotFoundError:
        return _user_not_found()
    except SQLAlchemyError:
        return _service_unavailable()

    return _user_response(user)


@users.delete("/users/me/image")
@require_auth
def delete_my_image() -> tuple[Response, int]:
    """Remove the authenticated user's profile image."""
    identity = get_authenticated_user()

    try:
        user = get_profile_service().delete_image(identity.user_id)
    except UserNotFoundError:
        return _user_not_found()
    except SQLAlchemyError:
        return _service_unavailable()

    return _user_response(user)


@users.get("/users/<uuid:user_id>/image")
def get_user_image(user_id: UUID) -> Response | tuple[Response, int]:
    """Return a user's profile image so it can be shown in an img element."""
    try:
        image = get_profile_service().get_image(user_id)
    except SQLAlchemyError:
        return _service_unavailable()

    if image is None:
        return api_error("not_found", "Profile image was not found.", 404)

    response = Response(image.data, mimetype=image.content_type)
    response.headers["Cache-Control"] = "private, max-age=300"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


@users.get("/users/me/author-requests")
@require_auth
def get_my_author_request() -> tuple[Response, int]:
    """Return the authenticated user's latest author role request."""
    identity = get_authenticated_user()

    try:
        latest = get_author_request_service().latest_for_user(identity.user_id)
    except SQLAlchemyError:
        return _service_unavailable()

    response = jsonify(request=None if latest is None else public_author_request(latest))
    response.headers["Cache-Control"] = "no-store"

    return response, 200


@users.post("/users/me/author-requests")
@require_auth
def create_author_request() -> tuple[Response, int]:
    """Ask administrators for the author role."""
    identity = get_authenticated_user()

    try:
        created = get_author_request_service().create_request(identity.user_id)
    except AuthorRequestPendingError:
        return api_error(
            "author_request_pending",
            "An author request is already waiting for a decision.",
            409,
        )
    except AuthorRequestNotAllowedError:
        return api_error("already_author", "User already has the author role.", 409)
    except UserNotFoundError:
        return _user_not_found()
    except SQLAlchemyError:
        return _service_unavailable()

    response = jsonify(public_author_request(created))
    response.headers["Cache-Control"] = "no-store"

    return response, 201
