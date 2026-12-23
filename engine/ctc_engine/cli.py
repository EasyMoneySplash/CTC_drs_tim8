"""Controlled command line operations for the Engine."""

import click
from flask.cli import with_appcontext
from sqlalchemy.exc import SQLAlchemyError

from ctc_engine.database import get_database
from ctc_engine.services.admin_service import AdminService
from ctc_engine.services.profile_service import UserNotFoundError
from ctc_engine.services.user_validation import parse_email


@click.command("promote-admin")
@click.argument("email")
@with_appcontext
def promote_admin(email: str) -> None:
    """Give the administrator role to an already registered account."""
    normalized = parse_email(email)

    if normalized is None:
        raise click.ClickException("A valid email address is required.")

    try:
        user = AdminService(get_database()).promote_to_admin(normalized)
    except UserNotFoundError:
        raise click.ClickException("No account is registered with this email.") from None
    except SQLAlchemyError:
        raise click.ClickException("Database is temporarily unavailable.") from None

    click.echo(f"User {user.email} is now an administrator.")
