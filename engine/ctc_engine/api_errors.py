"""Shared JSON error contract for application API endpoints."""

from flask import Response, jsonify


def api_error(code: str, message: str, status: int) -> tuple[Response, int]:
    """Return an explicitly chosen public error, without exception details."""
    response = jsonify(error={"code": code, "message": message})
    response.headers["Cache-Control"] = "no-store"
    return response, status
