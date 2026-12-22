"""Tests for the application factory and liveness endpoint."""

import pytest

from ctc_engine import create_app
from ctc_engine.config import Settings

pytestmark = pytest.mark.unit


def test_liveness_endpoint(settings: Settings) -> None:
    app = create_app(settings)

    with app.test_client() as client:
        response = client.get("/health/live")

        assert response.status_code == 200
        assert response.is_json
        assert response.get_json() == {
            "status": "ok",
            "service": "ctc-engine",
        }


def test_liveness_rejects_post(settings: Settings) -> None:
    app = create_app(settings)

    with app.test_client() as client:
        response = client.post("/health/live")

        assert response.status_code == 405


def test_unknown_route_returns_not_found(settings: Settings) -> None:
    app = create_app(settings)

    with app.test_client() as client:
        response = client.get("/unknown")

        assert response.status_code == 404


def test_application_instances_are_independent(settings: Settings) -> None:
    first = create_app(settings)
    second = create_app(settings)

    first.config["TESTING"] = True

    assert first is not second
    assert first.testing
    assert not second.testing


def test_factory_loads_settings(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("ctc_engine.load_settings", lambda: settings)

    app = create_app()

    assert app.secret_key == settings.flask_secret_key
    assert app.extensions["ctc_settings"] is settings
