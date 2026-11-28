"""IMAP transport (standard library only).

A new mail is an UNSEEN one. We read it with `BODY.PEEK[]` (which does not set the
\\Seen flag), process it, then flag it ourselves: a crash between the two means
the mail is seen again, and the `ProcessedMail` table makes that harmless.
"""
from __future__ import annotations

import hashlib
import imaplib
from contextlib import contextmanager
from email import message_from_bytes, policy
from email.utils import getaddresses

from django.conf import settings

from apps.mailbox.security import address, html_to_text
from apps.mailbox.transports.base import IncomingMail, MailTransport


def parse_message(raw: bytes, ref: str = "") -> IncomingMail:
    """Turn raw RFC 822 bytes into an `IncomingMail` (pure: easy to test)."""
    message = message_from_bytes(raw, policy=policy.default)
    headers = {name.lower(): str(value) for name, value in reversed(message.items())}  # first value wins

    body_part = message.get_body(preferencelist=("plain", "html"))
    body = ""
    if body_part is not None:
        body = body_part.get_content()
        if body_part.get_content_type() == "text/html":
            body = html_to_text(body)

    message_id = headers.get("message-id", "").strip() or f"<sha1-{hashlib.sha1(raw).hexdigest()}@missing-message-id>"
    in_reply_to = headers.get("in-reply-to", "").strip()
    references = headers.get("references", "").strip()
    first_reference = references.split()[0] if references.split() else ""
    recipients = [address(a) for _, a in getaddresses([headers.get("to", ""), headers.get("cc", "")]) if a]

    return IncomingMail(
        message_id=message_id,
        sender=address(headers.get("from")),
        sender_header=address(headers.get("sender")),
        subject=headers.get("subject", ""),
        body=body,
        in_reply_to=in_reply_to,
        references=references,
        # A thread = the root of its References, else the mail it replies to, else itself.
        thread_key=first_reference or in_reply_to or message_id,
        recipients=recipients,
        headers=headers,
        transport_ref=ref,
    )


class ImapTransport(MailTransport):
    def _open(self) -> imaplib.IMAP4:
        connect = imaplib.IMAP4_SSL if settings.MAIL_IMAP_SSL else imaplib.IMAP4
        connection = connect(settings.MAIL_IMAP_HOST, settings.MAIL_IMAP_PORT, timeout=30)
        connection.login(settings.MAIL_IMAP_USER, settings.MAIL_IMAP_PASSWORD)
        status, _ = connection.select(settings.MAIL_IMAP_FOLDER)
        if status != "OK":
            raise ConnectionError(f"Cannot select the IMAP folder {settings.MAIL_IMAP_FOLDER!r}")
        return connection

    @contextmanager
    def _session(self):
        connection = self._open()
        try:
            yield connection
        finally:
            try:
                connection.logout()
            except Exception:
                pass

    def check(self) -> None:
        with self._session():
            pass

    def fetch_new(self, limit: int = 20) -> list[IncomingMail]:
        mails: list[IncomingMail] = []
        with self._session() as connection:
            status, data = connection.uid("SEARCH", None, "UNSEEN")
            if status != "OK":
                raise ConnectionError("IMAP SEARCH failed")
            for uid in (data[0] or b"").split()[:limit]:
                status, parts = connection.uid("FETCH", uid, "(BODY.PEEK[])")
                raw = next((p[1] for p in parts or [] if isinstance(p, tuple)), None)
                if status == "OK" and raw:
                    mails.append(parse_message(raw, ref=uid.decode()))
        return mails

    def mark_done(self, mail: IncomingMail) -> None:
        if not mail.transport_ref:
            return
        with self._session() as connection:
            connection.uid("STORE", mail.transport_ref, "+FLAGS", "(\\Seen)")
