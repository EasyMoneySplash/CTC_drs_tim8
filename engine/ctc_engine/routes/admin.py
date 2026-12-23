"""Administrator REST API endpoints."""

from uuid import UUID

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

from ctc_engine.api_errors import api_error
from ctc_engine.auth_middleware import get_authenticated_user, require_auth
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.models.author_request import AuthorRequestStatus
from ctc_engine.models.user import UserRole
from ctc_engine.services.admin_service import AdminAccountProtectedError, AdminService
from ctc_engine.services.author_request_service import (
    AuthorRequestAlreadyDecidedError,
    AuthorRequestNotFoundError,
    AuthorRequestService,
)
from ctc_engine.services.author_request_validation import parse_decision
from ctc_engine.services.email_notifications import (
    EmailNotifier,
    build_author_decision_email,
)
from ctc_engine.services.profile_service import UserNotFoundError
from ctc_engine.services.public_author_request import public_author_request
from ctc_engine.services.public_user import public_user

admin = Blueprint("admin", __name__, url_prefix="/api/admin")

MAX_DECISION_BODY_BYTES = 8 * 1024


def get_admin_service() -> AdminService:
    """Create an administration service using existing application resources."""
    return AdminService(get_database())


def get_author_request_service() -> AuthorRequestService:
    """Create an author request service using existing application resources."""
    return AuthorRequestService(get_database())


def get_email_notifier() -> EmailNotifier:
    """Create an email notifier from the application settings."""
    settings = current_app.extensions.get("ctc_settings")

    if not isinstance(settings, Settings):
        raise RuntimeError("Application settings are not initialized.")

    return EmailNotifier(settings.smtp)


def _forbidden_unless_admin() -> tuple[Response, int] | None:
    """Return an error response when the current user is not an administrator."""
    if get_authenticated_user().role is not UserRole.ADMIN:
        return api_error("forbidden", "Administrator role is required.", 403)

    return None


def _service_unavailable() -> tuple[Response, int]:
    return api_error(
        "service_unavailable",
        "Administration service is temporarily unavailable.",
        503,
    )


@admin.get("/users")
@require_auth
def list_users() -> tuple[Response, int]:
    """Return all user accounts for the administrator."""
    forbidden = _forbidden_unless_admin()

    if forbidden is not None:
        return forbidden

    try:
        accounts = get_admin_service().list_users()
    except SQLAlchemyError:
        return _service_unavailable()

    response = jsonify(users=[public_user(account) for account in accounts])
    response.headers["Cache-Control"] = "no-store"

    return response, 200


@admin.delete("/users/<uuid:user_id>")
@require_auth
def delete_user(user_id: UUID) -> tuple[Response, int]:
    """Delete a user account; administrator accounts are protected."""
    forbidden = _forbidden_unless_admin()

    if forbidden is not None:
        return forbidden

    try:
        get_admin_service().delete_user(user_id)
    except UserNotFoundError:
        return api_error("not_found", "User was not found.", 404)
    except AdminAccountProtectedError:
        return api_error(
            "admin_protected",
            "Administrator accounts cannot be deleted.",
            409,
        )
    except IntegrityError:
        return api_error(
            "user_in_use",
            "User account is still referenced by other data.",
            409,
        )
    except SQLAlchemyError:
        return _service_unavailable()

    response = jsonify(message="User deleted successfully.")
    response.headers["Cache-Control"] = "no-store"

    return response, 200


@admin.get("/author-requests")
@require_auth
def list_author_requests() -> tuple[Response, int]:
    """Return author role requests, optionally filtered by status."""
    forbidden = _forbidden_unless_admin()

    if forbidden is not None:
        return forbidden

    raw_status = request.args.get("status")

    try:
        status = None if raw_status is None else AuthorRequestStatus(raw_status)
    except ValueError:
        return api_error("invalid_input", "Unknown author request status.", 400)

    try:
        requests = get_author_request_service().list_requests(status)
    except SQLAlchemyError:
        return _service_unavailable()

    response = jsonify(requests=[public_author_request(item) for item in requests])
    response.headers["Cache-Control"] = "no-store"

    return response, 200


@admin.patch("/author-requests/<uuid:request_id>")
@require_auth
def decide_author_request(request_id: UUID) -> tuple[Response, int]:
    """Approve or reject a pending request and notify the user by email."""
    forbidden = _forbidden_unless_admin()

    if forbidden is not None:
        return forbidden

    request.max_content_length = MAX_DECISION_BODY_BYTES

    try:
        payload = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return api_error("invalid_input", "Request body is too large.", 413)

    decision = parse_decision(payload)

    if decision is None:
        return api_error(
            "invalid_input",
            "A decision is required; a rejection also needs a reason.",
            400,
        )

    try:
        decided = get_author_request_service().decide(
            request_id,
            get_authenticated_user().user_id,
            decision,
        )
    except AuthorRequestNotFoundError:
        return api_error("not_found", "Author request was not found.", 404)
    except AuthorRequestAlreadyDecidedError:
        return api_error(
            "already_decided",
            "Author request has already been decided.",
            409,
        )
    except UserNotFoundError:
        return api_error("not_found", "User was not found.", 404)
    except SQLAlchemyError:
        return _service_unavailable()

    try:
        get_email_notifier().send(build_author_decision_email(decided))
    except OSError:
        current_app.logger.exception("Email notification could not be started.")

    response = jsonify(public_author_request(decided))
    response.headers["Cache-Control"] = "no-store"

    return response, 200
