"""Administrator REST API endpoints."""

from uuid import UUID

from flask import Blueprint, Response, jsonify
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from ctc_engine.api_errors import api_error
from ctc_engine.auth_middleware import get_authenticated_user, require_auth
from ctc_engine.database import get_database
from ctc_engine.models.user import UserRole
from ctc_engine.services.admin_service import AdminAccountProtectedError, AdminService
from ctc_engine.services.profile_service import UserNotFoundError
from ctc_engine.services.public_user import public_user

admin = Blueprint("admin", __name__, url_prefix="/api/admin")


def get_admin_service() -> AdminService:
    """Create an administration service using existing application resources."""
    return AdminService(get_database())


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
