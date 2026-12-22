"""Tests for SQLAlchemy infrastructure."""

from collections.abc import Iterator
from unittest.mock import MagicMock, Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine import create_app
from ctc_engine.config import Settings
from ctc_engine.database import Database, get_database

pytestmark = pytest.mark.unit


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    manager = Database(settings)

    try:
        yield manager
    finally:
        manager.dispose()


def test_database_configuration(
    database: Database,
    settings: Settings,
) -> None:
    url = database.engine.url

    assert url.drivername == "postgresql+psycopg"
    assert url.username == settings.postgres_user
    assert url.password == settings.postgres_password
    assert url.host == settings.postgres_host
    assert url.port == settings.postgres_port
    assert url.database == settings.postgres_database

    assert settings.postgres_password not in str(url)
    assert database.engine.hide_parameters


def test_session_factory(database: Database) -> None:
    with database.session_factory() as session:
        assert session.get_bind() is database.engine
        assert not session.expire_on_commit


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1, True), (0, False), (None, False)],
)
def test_connection_check(
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
    value: object,
    expected: bool,
) -> None:
    connection = MagicMock()

    connection.__enter__.return_value = connection
    connection.execute.return_value.scalar_one.return_value = value

    monkeypatch.setattr(
        database.engine,
        "connect",
        Mock(return_value=connection),
    )

    assert database.check_connection() is expected


def test_connection_failure(
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        database.engine,
        "connect",
        Mock(side_effect=SQLAlchemyError("Database unavailable")),
    )

    assert not database.check_connection()


def test_application_database(settings: Settings) -> None:
    app = create_app(settings)

    with app.app_context():
        database = get_database()

        try:
            assert app.extensions["ctc_database"] is database
        finally:
            database.dispose()


def test_missing_database(settings: Settings) -> None:
    app = create_app(settings)

    with app.app_context():
        database = get_database()

        try:
            del app.extensions["ctc_database"]

            with pytest.raises(RuntimeError, match="Database is not initialized"):
                get_database()
        finally:
            database.dispose()
