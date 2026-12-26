"""Send email over SMTP. In development the SMTP server is Mailpit, which keeps
every message in a local web inbox (http://localhost:8025) and delivers nothing
to the outside world.

Safety: unless ALLOW_EXTERNAL_SMTP=true, Relay refuses to talk to any SMTP host
other than Mailpit/localhost. That makes it impossible to email a real customer
by accident while developing.
"""

import logging
import smtplib
from email.message import EmailMessage as MimeMessage
from email.utils import formatdate, make_msgid

from app.core.config import Settings
from app.integrations.email.message import EmailMessage

logger = logging.getLogger(__name__)

LOCAL_SMTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "mailpit"})


class ExternalSmtpBlockedError(RuntimeError):
    pass


def ensure_smtp_allowed(settings: Settings) -> None:
    if settings.smtp_host not in LOCAL_SMTP_HOSTS and not settings.allow_external_smtp:
        raise ExternalSmtpBlockedError(
            f"SMTP host {settings.smtp_host!r} is not local. Set ALLOW_EXTERNAL_SMTP=true "
            "only when you really intend to send real email."
        )


def build_mime(message: EmailMessage, sender: str) -> MimeMessage:
    mime = MimeMessage()
    headers = dict(message.headers)
    # A caller may set From / Message-ID itself (customer replies need a fixed
    # Message-ID so a retry can be recognised); otherwise use the defaults.
    mime["From"] = headers.pop("From", sender)
    mime["To"] = message.to
    mime["Subject"] = message.subject
    mime["Date"] = formatdate(localtime=False)
    mime["Message-ID"] = headers.pop("Message-ID", make_msgid(domain="relay.local"))
    for name, value in headers.items():
        mime[name] = value
    mime.set_content(message.text)
    if message.html:
        mime.add_alternative(message.html, subtype="html")
    return mime


def send_via_smtp(message: EmailMessage, settings: Settings) -> None:
    ensure_smtp_allowed(settings)
    mime = build_mime(message, settings.email_from)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
        client.send_message(mime)
    logger.info("Email sent (%s)", message.kind)
