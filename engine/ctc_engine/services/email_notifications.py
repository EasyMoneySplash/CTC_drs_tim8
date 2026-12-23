"""Asynchronous email notifications sent from a separate process."""

import logging
import multiprocessing
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage

from ctc_engine.config import SmtpSettings
from ctc_engine.services.author_request_service import AuthorRequestView

SMTP_TIMEOUT_SECONDS = 10

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OutgoingEmail:
    recipient: str
    subject: str
    body: str


def build_author_decision_email(request: AuthorRequestView) -> OutgoingEmail:
    """Build the email that informs a user about the administrator's decision."""
    if request.rejection_reason is None:
        subject = "CTC - zahtev za ulogu autora je odobren"
        outcome = (
            "Vaš zahtev za ulogu autora je odobren. "
            "Posle sledeće prijave možete da objavljujete ribolovne lokacije."
        )
    else:
        subject = "CTC - zahtev za ulogu autora je odbijen"
        outcome = (
            "Vaš zahtev za ulogu autora je odbijen.\n\n"
            f"Razlog odbijanja:\n{request.rejection_reason}"
        )

    body = f"Zdravo {request.first_name},\n\n{outcome}\n\nCTC tim\n"

    return OutgoingEmail(recipient=request.email, subject=subject, body=body)


def deliver_email(settings: SmtpSettings | None, email: OutgoingEmail) -> bool:
    """Send one email synchronously and report whether it was delivered."""
    if settings is None:
        logger.warning(
            "SMTP is not configured; email for %s was logged only: %s",
            email.recipient,
            email.subject,
        )
        return False

    try:
        # EmailMessage validates header values and rejects line breaks in them.
        message = EmailMessage()
        message["From"] = settings.sender
        message["To"] = email.recipient
        message["Subject"] = email.subject
        message.set_content(email.body)

        if settings.security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.host,
                settings.port,
                timeout=SMTP_TIMEOUT_SECONDS,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(settings.host, settings.port, timeout=SMTP_TIMEOUT_SECONDS)

        with client:
            if settings.security == "starttls":
                client.starttls(context=ssl.create_default_context())

            if settings.username is not None and settings.password is not None:
                client.login(settings.username, settings.password)

            client.send_message(message)

    except (smtplib.SMTPException, OSError, ValueError) as error:
        logger.error("Email delivery failed: %s", type(error).__name__)
        return False

    logger.info("Email delivered: %s", email.subject)
    return True


def _deliver_in_child_process(settings: SmtpSettings | None, email: OutgoingEmail) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    deliver_email(settings, email)


class EmailNotifier:
    """Send email in a separate process so HTTP requests never wait for SMTP."""

    def __init__(self, settings: SmtpSettings | None) -> None:
        self._settings = settings
        self._context = multiprocessing.get_context("spawn")

    def send(self, email: OutgoingEmail) -> None:
        """Start delivery and return immediately."""
        process = self._context.Process(
            target=_deliver_in_child_process,
            args=(self._settings, email),
            name="ctc-email",
        )
        process.start()
