"""CTC Engine application."""

from flask import Flask

from ctc_engine.cli import promote_admin
from ctc_engine.config import Settings, load_settings
from ctc_engine.database import Database
from ctc_engine.redis_store import RedisStore
from ctc_engine.routes.admin import admin
from ctc_engine.routes.auth import auth
from ctc_engine.routes.author_request_socket import register_author_request_socket
from ctc_engine.routes.health import health
from ctc_engine.routes.locations import locations
from ctc_engine.routes.users import users


def create_app(settings: Settings | None = None) -> Flask:
    """Create and configure the Flask application."""
    config = load_settings() if settings is None else settings

    app = Flask(__name__)
    app.logger.setLevel(config.log_level)

    app.secret_key = config.flask_secret_key
    app.config["CTC_APP_NAME"] = config.app_name
    app.config["CTC_ENVIRONMENT"] = config.environment

    app.extensions["ctc_settings"] = config
    app.extensions["ctc_database"] = Database(config)
    app.extensions["ctc_redis"] = RedisStore(config)

    app.register_blueprint(health)
    app.register_blueprint(auth)
    app.register_blueprint(users)
    app.register_blueprint(locations)
    app.register_blueprint(admin)

    register_author_request_socket(app)

    app.cli.add_command(promote_admin)

    return app
