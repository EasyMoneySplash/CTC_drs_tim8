"""Fishing location API."""

import json
from uuid import UUID

from flask import Blueprint, Response, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine.api_errors import api_error
from ctc_engine.auth_middleware import get_authenticated_user, require_auth
from ctc_engine.services.locations import (
    InvalidLocationError,
    MissingLocationError,
    read_image,
    read_locations,
    write_location,
)
from ctc_engine.services.profile_images import MAX_PROFILE_IMAGE_BYTES, validate_profile_image

locations = Blueprint("locations", __name__, url_prefix="/api/locations")


@locations.route("", methods=["GET", "POST"])
@locations.route("/<uuid:location_id>", methods=["GET", "PATCH", "DELETE"])
@require_auth
def handle_location(location_id: UUID | None = None) -> tuple[Response, int]:
    try:
        if request.method in ("GET", "HEAD"):
            return jsonify(read_locations(location_id)), 200
        image = None
        remove_image = False
        data = request.get_json(silent=True)
        if request.mimetype == "multipart/form-data":
            try:
                data = json.loads(request.form.get("payload", ""))
            except ValueError:
                return api_error("invalid_input", "Invalid payload.", 400)
            upload = request.files.get("image")
            remove_image = request.form.get("remove_image") == "true"
            if upload is not None:
                raw = upload.stream.read(MAX_PROFILE_IMAGE_BYTES + 1)
                if len(raw) > MAX_PROFILE_IMAGE_BYTES:
                    return api_error("too_large", "Maximum image size is 1 MiB.", 413)
                kind = validate_profile_image(upload.mimetype, raw)
                if not kind or remove_image:
                    return api_error("invalid_image", "Invalid image.", 415)
                image = (kind, raw)
        result = write_location(
            get_authenticated_user(),
            location_id,
            data,
            image=image,
            remove_image=remove_image,
            delete=request.method == "DELETE",
        )
        return jsonify(result), 201 if request.method == "POST" else 200
    except InvalidLocationError as exc:
        return api_error("invalid_input", f"Invalid location field: {exc}", 400)
    except PermissionError:
        return api_error("forbidden", "Only the location author can perform this action.", 403)
    except MissingLocationError:
        return api_error("not_found", "Location not found.", 404)
    except SQLAlchemyError:
        return api_error("service_unavailable", "Location service unavailable.", 503)


@locations.get("/<uuid:location_id>/image")
@require_auth
def location_image(location_id: UUID) -> Response | tuple[Response, int]:
    try:
        kind, data = read_image(location_id)
    except MissingLocationError:
        return api_error("not_found", "Image not found.", 404)
    except SQLAlchemyError:
        return api_error("service_unavailable", "Image unavailable.", 503)
    return Response(
        data,
        mimetype=kind,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
