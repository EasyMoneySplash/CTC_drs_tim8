"""Database infrastructure and SQLAlchemy session management."""

from flask import current_app
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ctc_engine.config import Settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class Database:
    """Manage database connections and session creation."""

    def __init__(self, settings: Settings) -> None:
        url = URL.create(
            drivername="postgresql+psycopg",
            username=settings.postgres_user,
            password=settings.postgres_password,
            host=settings.postgres_host,
            port=settings.postgres_port,
            database=settings.postgres_database,
        )

        self.engine: Engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            pool_timeout=5,
            connect_args={"connect_timeout": 5},
            hide_parameters=True,
        )

        self.session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )

    def check_connection(self) -> bool:
        """Check whether the database is reachable."""
        try:
            with self.engine.connect() as connection:
                result = connection.execute(text("SELECT 1")).scalar_one()
                return isinstance(result, int) and result == 1
        except SQLAlchemyError:
            return False

    def dispose(self) -> None:
        """Release the connection pool."""
        self.engine.dispose()


def get_database() -> Database:
    """Retrieve the database manager from the active application."""
    database = current_app.extensions.get("ctc_database")

    if not isinstance(database, Database):
        raise RuntimeError("Database is not initialized.")

    return database
