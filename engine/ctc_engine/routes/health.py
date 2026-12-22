"""Health check endpoints."""

from flask import Blueprint, Response, jsonify

from ctc_engine.database import get_database
from ctc_engine.redis_store import get_redis_store

health = Blueprint("health", __name__)


@health.get("/health/live")
def liveness() -> Response:
    """Return the current application liveness status."""
    return jsonify(status="ok", service="ctc-engine")


@health.get("/health/ready")
def readiness() -> tuple[Response, int]:
    """Check whether required infrastructure is available."""
    postgres_ok = get_database().check_connection()
    redis_ok = get_redis_store().check_connection()

    ready = postgres_ok and redis_ok

    response = jsonify(
        status="ready" if ready else "not_ready",
        checks={
            "postgres": "up" if postgres_ok else "down",
            "redis": "up" if redis_ok else "down",
        },
    )

    response.headers["Cache-Control"] = "no-store"

    return response, 200 if ready else 503
