"""The email adapter: one small interface, several ways to deliver.

Business code calls `get_sender().send(message)` and never knows whether the
email goes to Mailpit (development), a real SMTP server (later, only when
ALLOW_EXTERNAL_SMTP=true) or an in-memory list (tests). Swapping the delivery
method means adding one class here; nothing else changes. That is the
*adapter pattern* (explained in docs/ARCHITECTURE.md).
"""

from typing import Protocol

from app.core.config import get_settings
from app.integrations.email.message import EmailMessage
from app.integrations.email.smtp import send_via_smtp


class EmailSender(Protocol):
    name: str

    def send(self, message: EmailMessage) -> None: ...


class SmtpSender:
    name = "smtp"

    def send(self, message: EmailMessage) -> None:
        send_via_smtp(message, get_settings())


class MemorySender:
    """Keeps emails in a list (tests). Shares the outbox with Relay's own emails."""

    name = "memory"

    def send(self, message: EmailMessage) -> None:
        from app.services.email_service import MEMORY_OUTBOX

        MEMORY_OUTBOX.append(message)


def get_sender() -> EmailSender:
    if get_settings().email_backend == "memory":
        return MemorySender()
    return SmtpSender()
