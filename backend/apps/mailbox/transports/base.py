"""What every mail transport provides: read new mails, mark them done, answer.

Two implementations: IMAP (default, works with Gmail, Outlook.com, Dovecot,
GreenMail...) and EWS (Exchange, optional). Add yours (Microsoft Graph, Gmail API)
by subclassing `MailTransport`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django.conf import settings
from django.core.mail import EmailMultiAlternatives


@dataclass
class IncomingMail:
    message_id: str
    sender: str  # `From`: the identity we may act for
    subject: str
    body: str  # plain text (HTML already converted)
    sender_header: str = ""  # `Sender`: differs from `From` on "sent on behalf of"
    in_reply_to: str = ""
    references: str = ""
    thread_key: str = ""
    recipients: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)  # lower-cased names
    transport_ref: str = ""  # how the transport finds this mail again (IMAP UID, EWS id)


class MailTransport:
    """Base class. `send_reply` defaults to SMTP through Django's e-mail backend."""

    def check(self) -> None:
        """Raise if the mailbox cannot be reached (used by `watch_mailbox --check`)."""
        raise NotImplementedError

    def fetch_new(self, limit: int = 20) -> list[IncomingMail]:
        raise NotImplementedError

    def mark_done(self, mail: IncomingMail) -> None:
        """Flag the mail so it is not fetched again (the DB trace is the real guard)."""
        raise NotImplementedError

    def send_reply(self, *, to: str, subject: str, body: str, message_id: str, in_reply_to: str = "", references: str = "") -> None:
        # `Auto-Submitted`: auto-responders never answer an automatic answer (no mail loop).
        headers = {"Message-ID": message_id, "Auto-Submitted": "auto-replied", "X-Auto-Response-Suppress": "All"}
        if in_reply_to:
            headers["In-Reply-To"] = in_reply_to
        if references:
            headers["References"] = references
        EmailMultiAlternatives(
            subject=subject,
            body=body,
            from_email=settings.MAIL_REPLY_FROM or None,
            to=[to],
            headers=headers,
        ).send(fail_silently=False)
