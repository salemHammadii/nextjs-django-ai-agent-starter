"""From an incoming mail to an agent run, then to the answer by e-mail.

The mail is another CLIENT of the same agent as the chat: same payload, same
identity stamping (`apps.chat.services.agui`). Rules, in order:

1. a mail already seen (same Message-ID) is skipped: "exactly once";
2. a mail written by the watched mailbox itself is skipped (anti-loop);
3. automatic mails (out-of-office, lists) are never answered;
4. the sender must be allowed (domain, no delegation, optional proof);
5. the sender must match an ACTIVE user: the agent acts as that user, and the
   answer goes to the address in the database, never to a `Reply-To`;
6. a daily quota protects the LLM bill from a flood;
7. only the NEW text is the request; the quoted history is untrusted data;
8. one conversation per mail thread: two threads never share memory.
"""
from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.chat.services.agui import run_turn_sync
from apps.mailbox.models import ProcessedMail
from apps.mailbox.security import (
    address,
    build_prompt,
    domain_allowed,
    is_automatic,
    neutralize_external_links,
    split_new_text,
    verify_sender,
)
from apps.mailbox.transports import IncomingMail, MailTransport

logger = logging.getLogger(__name__)


def find_user(email: str):
    """The ACTIVE user with this address, or None. Superusers sign in through /admin only."""
    if not email:
        return None
    return get_user_model().objects.filter(email__iexact=email, is_active=True, is_superuser=False).first()


def reply_subject(subject: str) -> str:
    subject = (subject or "").strip()
    if not subject:
        return "Re: your request"
    return subject if subject.lower().startswith("re:") else f"Re: {subject}"


def thread_id(mail: IncomingMail) -> str:
    """A stable, short id per mail thread (the agent's memory key)."""
    return "mail:" + hashlib.sha1(mail.thread_key.encode()).hexdigest()[:16]


def quote(mail: IncomingMail, limit: int = 4000) -> str:
    """The "original message" block at the bottom of a reply, like a mail client does."""
    text = (mail.body or "").strip()
    if not text:
        return ""
    if len(text) > limit:
        text = text[:limit] + "\n... (quote truncated)"
    quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in text.splitlines())
    return f"\n\n----- Original message -----\nFrom: {mail.sender}\nSubject: {mail.subject}\n\n{quoted}"


def _record(mail: IncomingMail, status: str, reason: str = "", user=None) -> ProcessedMail:
    return ProcessedMail.objects.create(
        message_id=mail.message_id[:512], sender=mail.sender[:254], subject=mail.subject[:512], user=user, status=status, reason=reason[:2000]
    )


def _over_quota(user) -> bool:
    since = timezone.now() - timedelta(days=1)
    return ProcessedMail.objects.filter(user=user, status=ProcessedMail.Status.ANSWERED, created_at__gte=since).count() >= settings.MAIL_DAILY_QUOTA


def process_mail(mail: IncomingMail, transport: MailTransport) -> ProcessedMail | None:
    """Handle one mail exactly once. Returns its trace, or None if it was already known."""
    if ProcessedMail.objects.filter(message_id=mail.message_id[:512]).exists():
        return None

    own_addresses = {address(settings.MAIL_REPLY_FROM), address(getattr(settings, "MAIL_IMAP_USER", "")), address(getattr(settings, "EWS_MAILBOX", ""))} - {""}
    if mail.sender in own_addresses:
        return _record(mail, ProcessedMail.Status.IGNORED, "written by the watched mailbox itself")
    if is_automatic(mail.headers):
        return _record(mail, ProcessedMail.Status.IGNORED, "automatic mail")

    verdict = verify_sender(author=mail.sender, sender=mail.sender_header, headers=mail.headers)
    if not verdict.accepted:
        logger.warning("Mail %s refused: %s", mail.message_id, verdict.reason)
        return _record(mail, ProcessedMail.Status.IGNORED, verdict.reason)

    user = find_user(mail.sender)
    if user is None:
        return _record(mail, ProcessedMail.Status.IGNORED, "no active account for this address")
    if _over_quota(user):
        return _record(mail, ProcessedMail.Status.IGNORED, "daily mail quota reached", user)

    try:
        new_text, history = split_new_text(mail.body)
        prompt = build_prompt(new_text=new_text, history=history, limit=settings.MAIL_PROMPT_MAX_CHARS)
        if not prompt:
            return _record(mail, ProcessedMail.Status.IGNORED, "empty message", user)

        state = run_turn_sync(user=user, text=prompt, thread=thread_id(mail))
        if state.interrupted:
            # Human-in-the-loop by mail is an exercise (docs/exercises/03-hitl.md): refuse cleanly for now.
            answer = "This request needs your confirmation, which is not available by e-mail yet. Please use the web app."
        elif state.error_emitted or not state.assistant_text.strip():
            raise RuntimeError("the agent returned no usable answer")
        else:
            answer = state.assistant_text.strip()

        if not domain_allowed(user.email):  # never write outside the allowed domains
            return _record(mail, ProcessedMail.Status.FAILED, "the user's address is outside the allowed domains", user)
        if settings.MAIL_REPLY_ENABLED:
            transport.send_reply(
                to=user.email,
                subject=reply_subject(mail.subject),
                body=neutralize_external_links(answer) + quote(mail),
                message_id=f"<{uuid.uuid4().hex}@{(settings.MAIL_REPLY_FROM.rsplit('@', 1)[-1] or 'localhost')}>",
                in_reply_to=mail.message_id,
                references=mail.references or mail.message_id,
            )
        return _record(mail, ProcessedMail.Status.ANSWERED, user=user)
    except Exception as exc:
        logger.exception("Mail %s failed", mail.message_id)
        return _record(mail, ProcessedMail.Status.FAILED, str(exc), user)


def poll_once(transport: MailTransport, limit: int = 20) -> int:
    """One cycle: fetch new mails, process each, flag it done. Returns how many were seen."""
    mails = transport.fetch_new(limit)
    for mail in mails:
        try:
            process_mail(mail, transport)
        finally:
            # Flag even a failure: it is recorded in the DB, and replaying it forever would loop.
            try:
                transport.mark_done(mail)
            except Exception:
                logger.exception("Could not flag mail %s as done", mail.message_id)
    return len(mails)
