"""Tests for infrastructure readiness."""

from unittest.mock import Mock

import pytest

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import get_database
from ctc_engine.redis_store import get_redis_store

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("postgres_ok", "redis_ok", "status_code"),
    [
        (True, True, 200),
        (False, True, 503),
        (True, False, 503),
        (False, False, 503),
    ],
)
def test_readiness(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    postgres_ok: bool,
    redis_ok: bool,
    status_code: int,
) -> None:
    app = create_app(settings)

    with app.app_context():
        database = get_database()
        store = get_redis_store()

        postgres_check = Mock(return_value=postgres_ok)
        redis_check = Mock(return_value=redis_ok)

        monkeypatch.setattr(database, "check_connection", postgres_check)
        monkeypatch.setattr(store, "check_connection", redis_check)

        try:
            with app.test_client() as client:
                response = client.get("/health/ready")

                assert response.status_code == status_code
                assert response.headers["Cache-Control"] == "no-store"

                assert response.get_json() == {
                    "status": "ready" if status_code == 200 else "not_ready",
                    "checks": {
                        "postgres": "up" if postgres_ok else "down",
                        "redis": "up" if redis_ok else "down",
                    },
                }

                postgres_check.assert_called_once_with()
                redis_check.assert_called_once_with()
        finally:
            database.dispose()
            store.close()


def test_liveness_is_independent(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app(settings)

    with app.app_context():
        database = get_database()
        store = get_redis_store()

        postgres_check = Mock(return_value=False)
        redis_check = Mock(return_value=False)

        monkeypatch.setattr(database, "check_connection", postgres_check)
        monkeypatch.setattr(store, "check_connection", redis_check)

        try:
            with app.test_client() as client:
                response = client.get("/health/live")

                assert response.status_code == 200

                postgres_check.assert_not_called()
                redis_check.assert_not_called()
        finally:
            database.dispose()
            store.close()
