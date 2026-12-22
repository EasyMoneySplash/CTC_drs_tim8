"""Tests for shared models and API contracts."""

from flask import Flask
from sqlalchemy import Table, inspect
from sqlalchemy.orm import ColumnProperty

from ctc_engine.api_errors import api_error
from ctc_engine.models.user import User, UserRole


def test_user_role_contract() -> None:
    assert {role.value for role in UserRole} == {"angler", "author", "admin"}


def test_user_mapping() -> None:
    mapper = inspect(User)
    assert isinstance(mapper.local_table, Table)
    assert mapper.local_table.fullname == "public.users"
    assert {column.key for column in mapper.primary_key} == {"id"}
    password = mapper.get_property("password_hash")
    assert isinstance(password, ColumnProperty)
    assert password.deferred
    assert not mapper.columns.email.nullable
    assert mapper.columns.profile_image_key.nullable
    assert mapper.columns.role.server_default is not None


def test_api_error_contract() -> None:
    app = Flask(__name__)
    with app.app_context():
        response, status = api_error("invalid_input", "Invalid data.", 400)
        assert status == 400
        assert response.get_json() == {
            "error": {"code": "invalid_input", "message": "Invalid data."}
        }
        assert response.headers["Cache-Control"] == "no-store"
