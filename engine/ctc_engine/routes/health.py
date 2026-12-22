"""Health check endpoints."""

from flask import Blueprint, Response, jsonify

health = Blueprint("health", __name__)


@health.get("/health/live")
def liveness() -> Response:
    """Return the current application liveness status."""
    return jsonify(status="ok", service="ctc-engine")
