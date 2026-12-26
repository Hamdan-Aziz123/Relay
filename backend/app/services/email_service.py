"""Send Relay's own emails (invitations, password resets).

How an email leaves Relay depends on EMAIL_BACKEND:
- celery (normal): the API queues a job; the worker connects to SMTP (Mailpit).
  The user isn't kept waiting, and a temporary SMTP problem is retried.
- sync:   sent during the request (useful when debugging).
- memory: appended to `MEMORY_OUTBOX` (unit tests read it).

Customer-facing emails written by the AI (Phase 6) do NOT use this path: they
need human approval first.

Call `send_email` only after the database transaction has been committed, so
we never email a link for something that was rolled back.
"""

import html
import logging

from app.core.config import Settings, get_settings
from app.integrations.email.message import EmailMessage
from app.integrations.email.smtp import send_via_smtp

logger = logging.getLogger(__name__)

MEMORY_OUTBOX: list[EmailMessage] = []


def send_email(message: EmailMessage, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    if settings.email_backend == "memory":
        MEMORY_OUTBOX.append(message)
        return
    if settings.email_backend == "sync":
        send_via_smtp(message, settings)
        return
    from app.workers.tasks import send_email_task  # imported late: avoids a cycle

    try:
        send_email_task.delay(message.to_dict())
    except Exception:
        # Redis down: the action itself succeeded, so don't fail the request.
        # The user can press "Resend" later. Logged without the email content.
        logger.exception("Could not queue %s email", message.kind)


# ---------------------------------------------------------------- templates


def _layout(title: str, body_html: str) -> str:
    return (
        '<div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;'
        'color:#0F172A;font-size:14px;line-height:1.5">'
        '<div style="font-weight:700;font-size:17px;color:#172554;margin-bottom:16px">Relay</div>'
        f'<h1 style="font-size:20px;margin:0 0 12px">{html.escape(title)}</h1>'
        f"{body_html}"
        '<p style="color:#64748B;font-size:12px;margin-top:24px">'
        "You received this because someone used Relay with this email address.</p></div>"
    )


def _button(url: str, label: str) -> str:
    return (
        f'<p><a href="{html.escape(url, quote=True)}" '
        'style="display:inline-block;background:#2563EB;'
        'color:#FFFFFF;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:600">'
        f"{html.escape(label)}</a></p>"
    )


def invitation_email(
    *,
    to: str,
    organization_name: str,
    inviter_name: str,
    role_name: str,
    accept_url: str,
    valid_days: int,
    personal_message: str | None,
) -> EmailMessage:
    subject = f"{inviter_name} invited you to {organization_name} on Relay"
    note = f'\n\n"{personal_message}"' if personal_message else ""
    text = (
        f"{inviter_name} invited you to join {organization_name} on Relay as {role_name}."
        f"{note}\n\nAccept the invitation: {accept_url}\n\n"
        f"The link expires in {valid_days} days."
    )
    note_html = (
        f'<blockquote style="margin:12px 0;padding-left:12px;border-left:3px solid #E2E8F0;'
        f'color:#475569">{html.escape(personal_message)}</blockquote>'
        if personal_message
        else ""
    )
    body = (
        f"<p>{html.escape(inviter_name)} invited you to join "
        f"<strong>{html.escape(organization_name)}</strong> on Relay as "
        f"<strong>{html.escape(role_name)}</strong>.</p>{note_html}"
        f"{_button(accept_url, 'Accept invitation')}"
        f'<p style="color:#475569">The link expires in {valid_days} days.</p>'
    )
    return EmailMessage(
        to=to, subject=subject, text=text, html=_layout(subject, body), kind="invitation"
    )


def password_reset_email(*, to: str, reset_url: str, valid_minutes: int) -> EmailMessage:
    subject = "Reset your Relay password"
    text = (
        "Someone asked to reset the password for this Relay account.\n\n"
        f"Choose a new password: {reset_url}\n\n"
        f"The link works once and expires in {valid_minutes} minutes. "
        "If you didn't ask for this, you can ignore this email."
    )
    body = (
        "<p>Someone asked to reset the password for this Relay account.</p>"
        f"{_button(reset_url, 'Choose a new password')}"
        f'<p style="color:#475569">The link works once and expires in {valid_minutes} minutes. '
        "If you didn't ask for this, you can ignore this email.</p>"
    )
    return EmailMessage(
        to=to, subject=subject, text=text, html=_layout(subject, body), kind="password_reset"
    )


def verification_email(*, to: str, name: str, verify_url: str, valid_hours: int) -> EmailMessage:
    subject = "Confirm your email for Relay"
    first = html.escape(name.split()[0]) if name.strip() else "there"
    text = (
        f"Hi {name.split()[0] if name.strip() else 'there'},\n\n"
        f"Please confirm this is your email address: {verify_url}\n\n"
        f"The link works once and expires in {valid_hours} hours. "
        "If you didn't create a Relay account, you can ignore this email."
    )
    body = (
        f"<p>Hi {first},</p><p>Please confirm this is your email address.</p>"
        f"{_button(verify_url, 'Confirm my email')}"
        f'<p style="color:#475569">The link works once and expires in {valid_hours} hours. '
        "If you didn't create a Relay account, you can ignore this email.</p>"
    )
    return EmailMessage(
        to=to, subject=subject, text=text, html=_layout(subject, body), kind="verification"
    )


_MEETING_SUBJECTS = {
    "confirmation": "Confirmed: {title}",
    "rescheduled": "New time: {title}",
    "cancelled": "Cancelled: {title}",
    "reminder": "Reminder: {title} tomorrow",
}
_MEETING_INTROS = {
    "confirmation": "your {what} is booked.",
    "rescheduled": "your {what} has moved to a new time.",
    "cancelled": "your {what} has been cancelled.",
    "reminder": "a reminder of your upcoming {what}.",
}


def meeting_email(
    *,
    kind: str,
    to: str,
    customer_name: str,
    organization_name: str,
    title: str,
    what: str,
    when_text: str,
    location: str | None,
    host_name: str,
    reason: str | None = None,
) -> EmailMessage:
    """Meeting emails to customers. Written by Relay's templates, not by AI, so they
    don't need approval (AI Agent → Calendar settings can switch them off)."""
    subject = _MEETING_SUBJECTS[kind].format(title=title)
    intro = _MEETING_INTROS[kind].format(what=what)
    details = [f"When: {when_text}", f"With: {host_name}, {organization_name}"]
    if location:
        details.append(f"Where: {location}")
    if reason:
        details.append(f"Reason: {reason}")
    text = (
        f"Dear {customer_name},\n\nThis is {organization_name}: {intro}\n\n"
        + "\n".join(details)
        + "\n\nIf the time doesn't suit you, simply reply to this email.\n\n"
        + f"Kind regards,\n{host_name}\n{organization_name}"
    )
    body = (
        f"<p>Dear {html.escape(customer_name)},</p>"
        f"<p>This is {html.escape(organization_name)}: {html.escape(intro)}</p>"
        + "".join(f"<p style='margin:4px 0'>{html.escape(line)}</p>" for line in details)
        + "<p style='color:#475569'>If the time doesn't suit you, simply reply to this email.</p>"
    )
    return EmailMessage(
        to=to, subject=subject, text=text, html=_layout(subject, body), kind=f"meeting_{kind}"
    )
