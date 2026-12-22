from flask import Blueprint, Response, jsonify, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import RequestEntityTooLarge

from ctc_engine.api_errors import api_error
from ctc_engine.database import get_database
from ctc_engine.services.public_user import public_user
from ctc_engine.services.registration_service import (
    EmailAlreadyRegisteredError,
    RegistrationService,
)
from ctc_engine.services.user_validation import parse_registration

users = Blueprint("users", __name__, url_prefix="/api")

MAX_REGISTRATION_BODY_BYTES = 16 * 1024


def get_registration_service() -> RegistrationService:
    """Create a registration service using existing application resources."""
    return RegistrationService(get_database())


@users.post("/auth/register")
def register() -> tuple[Response, int]:
    """Create a new user account with the angler role."""
    request.max_content_length = MAX_REGISTRATION_BODY_BYTES

    try:
        payload: object = request.get_json(silent=True)
    except RequestEntityTooLarge:
        return api_error(
            "invalid_input",
            "Request body is too large.",
            413,
        )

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

    response = jsonify(public_user(user))
    response.headers["Cache-Control"] = "no-store"

    return response, 201
