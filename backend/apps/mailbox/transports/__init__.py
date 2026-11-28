from django.conf import settings

from apps.mailbox.transports.base import IncomingMail, MailTransport

__all__ = ["IncomingMail", "MailTransport", "get_transport"]


def get_transport() -> MailTransport:
    """The transport chosen by `MAIL_TRANSPORT`: `imap` (default) or `ews`."""
    name = str(settings.MAIL_TRANSPORT).strip().lower()
    if name == "imap":
        from apps.mailbox.transports.imap import ImapTransport

        return ImapTransport()
    if name == "ews":
        from apps.mailbox.transports.ews import EwsTransport

        return EwsTransport()
    raise ValueError(f"Unknown MAIL_TRANSPORT {name!r} (expected 'imap' or 'ews')")
