"""Exchange Web Services transport (OPTIONAL: `uv sync --extra ews`).

Same contract as IMAP. Two Exchange specifics:
- sending goes through EWS too (same credentials): no SMTP relay to configure, and
  the `From` is naturally the watched mailbox;
- the server tells us whether it authenticated the sender
  (`X-MS-Exchange-Organization-AuthAs: Internal`), which `security.verify_sender`
  accepts as proof. A mail from the Internet claiming to come from your domain
  carries `Anonymous`.
"""
from __future__ import annotations

from django.conf import settings

from apps.mailbox.security import address, html_to_text
from apps.mailbox.transports.base import IncomingMail, MailTransport


def build_account():
    """Connect to the mailbox. `exchangelib` is imported here: only EWS users need it."""
    import urllib3
    from exchangelib import DELEGATE, Account, Configuration, Credentials
    from exchangelib.protocol import BaseProtocol, NoVerifyHTTPAdapter

    if not settings.EWS_VERIFY_CERT:
        BaseProtocol.HTTP_ADAPTER_CLS = NoVerifyHTTPAdapter
        urllib3.disable_warnings()

    configuration = Configuration(
        server=settings.EWS_SERVER,
        credentials=Credentials(settings.EWS_USER, settings.EWS_PASSWORD),
        auth_type=settings.EWS_AUTH_TYPE,
    )
    return Account(primary_smtp_address=settings.EWS_MAILBOX, config=configuration, autodiscover=False, access_type=DELEGATE)


def _headers(item) -> dict[str, str]:
    result: dict[str, str] = {}
    for header in getattr(item, "headers", None) or []:
        name = str(getattr(header, "name", "") or "").lower()
        if name and name not in result:
            result[name] = str(getattr(header, "value", "") or "")
    return result


class EwsTransport(MailTransport):
    def check(self) -> None:
        build_account().inbox  # the GetFolder call is what fails when the store is unavailable

    def fetch_new(self, limit: int = 20) -> list[IncomingMail]:
        account = build_account()
        mails: list[IncomingMail] = []
        for item in account.inbox.filter(is_read=False).order_by("datetime_received")[:limit]:
            conversation = getattr(item, "conversation_id", None)
            author = address(getattr(getattr(item, "author", None), "email_address", ""))
            body = html_to_text(str(getattr(item, "unique_body", "") or "")) or (item.text_body or "")
            mails.append(
                IncomingMail(
                    message_id=getattr(item, "message_id", None) or str(item.id),
                    sender=author,
                    sender_header=address(getattr(getattr(item, "sender", None), "email_address", "")),
                    subject=item.subject or "",
                    body=body,
                    in_reply_to=getattr(item, "in_reply_to", None) or "",
                    references=getattr(item, "references", None) or "",
                    thread_key=str(getattr(conversation, "id", "") or "") or str(item.id),
                    recipients=[address(m.email_address) for m in (item.to_recipients or [])],
                    headers=_headers(item),
                    transport_ref=str(item.id),
                )
            )
        return mails

    def mark_done(self, mail: IncomingMail) -> None:
        account = build_account()
        for item in account.inbox.filter(id=mail.transport_ref):
            item.is_read = True
            item.save(update_fields=["is_read"])

    def send_reply(self, *, to: str, subject: str, body: str, message_id: str, in_reply_to: str = "", references: str = "") -> None:
        from exchangelib import Mailbox, Message

        fields = {
            "account": build_account(),
            "subject": subject,
            "body": body,
            "to_recipients": [Mailbox(email_address=to)],
            "message_id": message_id,
        }
        if in_reply_to:
            fields["in_reply_to"] = in_reply_to
        if references:
            fields["references"] = references
        Message(**fields).send()
