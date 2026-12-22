"""CTC Engine application."""

from flask import Flask

from ctc_engine.routes.health import health


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)

    app.register_blueprint(health)

    return app
