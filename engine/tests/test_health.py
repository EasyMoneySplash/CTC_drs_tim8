"""Tests for the application factory and liveness endpoint."""

import pytest

from ctc_engine import create_app

pytestmark = pytest.mark.unit


def test_liveness_endpoint() -> None:
    app = create_app()

    with app.test_client() as client:
        response = client.get("/health/live")

        assert response.status_code == 200
        assert response.is_json
        assert response.get_json() == {
            "status": "ok",
            "service": "ctc-engine",
        }


def test_liveness_rejects_post() -> None:
    app = create_app()

    with app.test_client() as client:
        response = client.post("/health/live")

        assert response.status_code == 405


def test_unknown_route_returns_not_found() -> None:
    app = create_app()

    with app.test_client() as client:
        response = client.get("/unknown")

        assert response.status_code == 404


def test_application_instances_are_independent() -> None:
    first = create_app()
    second = create_app()

    first.config["TESTING"] = True

    assert first is not second
    assert first.testing
    assert not second.testing
