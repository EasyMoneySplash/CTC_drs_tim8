"""Tests for asynchronous email notifications."""

import logging
import smtplib
from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from ctc_engine.config import SmtpSettings
from ctc_engine.services.author_request_service import AuthorRequestView
from ctc_engine.services.email_notifications import (
    EmailNotifier,
    OutgoingEmail,
    _deliver_in_child_process,
    build_author_decision_email,
    deliver_email,
)
from tests.smtp_test_server import SmtpTestServer

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
EMAIL = OutgoingEmail(
    recipient="pera@example.com",
    subject="CTC - zahtev za ulogu autora je odbijen",
    body="Zdravo Pera,\n\nRazlog: nedostaju podaci.\n",
)


def make_view(reason: str | None) -> AuthorRequestView:
    return AuthorRequestView(
        id=uuid4(),
        status="approved" if reason is None else "rejected",
        rejection_reason=reason,
        created_at=NOW,
        decided_at=NOW,
        user_id=uuid4(),
        first_name="Pera",
        last_name="Perić",
        email="pera@example.com",
    )


@pytest.fixture
def smtp_server() -> Iterator[SmtpTestServer]:
    server = SmtpTestServer()
    server.start()

    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def plain_settings(server: SmtpTestServer) -> SmtpSettings:
    return SmtpSettings(
        host="127.0.0.1",
        port=server.port,
        security="none",
        sender="noreply@example.com",
    )


def test_approval_email() -> None:
    email = build_author_decision_email(make_view(None))

    assert email.recipient == "pera@example.com"
    assert "odobren" in email.subject
    assert "Zdravo Pera" in email.body
    assert "Razlog" not in email.body


def test_rejection_email_contains_reason() -> None:
    email = build_author_decision_email(make_view("Nedostaju podaci o iskustvu."))

    assert "odbijen" in email.subject
    assert "Nedostaju podaci o iskustvu." in email.body


def test_deliver_email_over_smtp(smtp_server: SmtpTestServer) -> None:
    assert deliver_email(plain_settings(smtp_server), EMAIL) is True
    assert smtp_server.wait_for_messages(1, timeout=5)

    message = smtp_server.messages[0]

    assert message["From"] == "noreply@example.com"
    assert message["To"] == "pera@example.com"
    assert message["Subject"] == EMAIL.subject
    assert "Razlog: nedostaju podaci." in message.as_string()


def test_notifier_delivers_from_a_separate_process(smtp_server: SmtpTestServer) -> None:
    EmailNotifier(plain_settings(smtp_server)).send(EMAIL)

    assert smtp_server.wait_for_messages(1, timeout=30)
    assert smtp_server.messages[0]["To"] == "pera@example.com"


def test_child_process_entry_point(smtp_server: SmtpTestServer) -> None:
    _deliver_in_child_process(plain_settings(smtp_server), EMAIL)

    assert smtp_server.wait_for_messages(1, timeout=5)


def test_notifier_does_not_wait_for_delivery() -> None:
    context = MagicMock()
    notifier = EmailNotifier(None)
    notifier._context = context

    notifier.send(EMAIL)

    context.Process.return_value.start.assert_called_once_with()
    context.Process.return_value.join.assert_not_called()
    assert context.Process.call_args.kwargs["args"] == (None, EMAIL)


def test_log_only_mode(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert deliver_email(None, EMAIL) is False

    assert "logged only" in caplog.text
    assert "pera@example.com" in caplog.text


def test_unreachable_server_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    server = SmtpTestServer()
    port = server.port
    server.server_close()

    settings = SmtpSettings(host="127.0.0.1", port=port, security="none", sender="a@b.com")

    with caplog.at_level(logging.ERROR):
        assert deliver_email(settings, EMAIL) is False

    assert "Email delivery failed" in caplog.text


def test_header_injection_is_rejected(smtp_server: SmtpTestServer) -> None:
    email = OutgoingEmail("pera@example.com\r\nBcc: x@example.com", EMAIL.subject, EMAIL.body)

    assert deliver_email(plain_settings(smtp_server), email) is False
    assert smtp_server.messages == []


@pytest.mark.parametrize(
    ("security", "client_name"),
    [("starttls", "SMTP"), ("ssl", "SMTP_SSL")],
)
def test_encrypted_delivery_with_login(
    monkeypatch: pytest.MonkeyPatch,
    security: str,
    client_name: str,
) -> None:
    client_class = MagicMock()
    client = client_class.return_value.__enter__.return_value = client_class.return_value
    monkeypatch.setattr(smtplib, client_name, client_class)

    settings = SmtpSettings(
        host="smtp.example.com",
        port=465 if security == "ssl" else 587,
        security=security,
        sender="noreply@example.com",
        username="mailer",
        password="secret-password",
    )

    assert deliver_email(settings, EMAIL) is True

    assert client_class.call_args.args == ("smtp.example.com", settings.port)
    assert client.starttls.called is (security == "starttls")
    client.login.assert_called_once_with("mailer", "secret-password")
    client.send_message.assert_called_once()


def test_rejected_login_is_logged(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client_class = MagicMock()
    client = client_class.return_value.__enter__.return_value = client_class.return_value
    client.login.side_effect = smtplib.SMTPAuthenticationError(535, b"denied")
    monkeypatch.setattr(smtplib, "SMTP", client_class)

    settings = SmtpSettings(
        host="smtp.example.com",
        port=587,
        security="starttls",
        sender="noreply@example.com",
        username="mailer",
        password="secret-password",
    )

    with caplog.at_level(logging.ERROR):
        assert deliver_email(settings, EMAIL) is False

    assert "SMTPAuthenticationError" in caplog.text
    assert "secret-password" not in caplog.text
    client.send_message.assert_not_called()
