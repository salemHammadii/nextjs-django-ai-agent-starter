"""Security rules of the mail channel: PURE functions, no network.

The mail channel is the most exposed entry point of the app: anybody can write to
the watched mailbox, and a `From` header is trivially forged. This module says:

- whether a mail comes from an **allowed** sender (domain, no delegation, and
  optionally proof of authentication);
- whether it is an **automatic** mail (out-of-office, bounce, mailing list) that
  must never be answered (two auto-responders would answer each other forever);
- what is the **new text** written by the sender, separated from the quoted
  history (which is only data, never an instruction);
- which links of an answer leave the allowed domains.

Everything is tuned through settings (`MAIL_*`, see `config/settings/base.py`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from email.utils import parseaddr
from html.parser import HTMLParser

from django.conf import settings

UNTRUSTED_TAG = "untrusted_content"


def address(value: str | None) -> str:
    """"Name <a@b.com>" -> "a@b.com" (lower case)."""
    if not value:
        return ""
    return (parseaddr(str(value))[1] or str(value)).strip().lower()


def allowed_domains() -> list[str]:
    raw = getattr(settings, "MAIL_ALLOWED_DOMAINS", ["example.com"])
    if isinstance(raw, str):
        raw = raw.split(",")
    return [d.strip().lower().lstrip("@.") for d in raw if d and d.strip()]


def host_allowed(host: str) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    return any(host == d or host.endswith(f".{d}") for d in allowed_domains())


def domain_allowed(value: str | None) -> bool:
    """`a@example.com` and `a@corp.example.com` pass; everything else does not."""
    mail = address(value)
    return "@" in mail and host_allowed(mail.rsplit("@", 1)[1])


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    reason: str = ""


def verify_sender(*, author: str, sender: str, headers: dict[str, str]) -> Verdict:
    """Does this mail come from a sender we may act for?

    - `From` (author) and `Sender` must be the same address: a "sent on behalf of"
      mail must not make the agent act for the delegating person;
    - the domain must be allowed (`MAIL_ALLOWED_DOMAINS`);
    - `MAIL_REQUIRE_AUTH_RESULTS=True` also requires the receiving server to have
      validated the sender (`Authentication-Results: ... dkim=pass` or `spf=pass`).
      Off by default so a local mailbox works; turn it on for a public mailbox.
      Exchange's own proof (`X-MS-Exchange-Organization-AuthAs: Internal`) is accepted too.
    """
    author, sender = address(author), address(sender)
    if not author:
        return Verdict(False, "missing sender")
    if sender and sender != author:
        return Verdict(False, "From and Sender differ (sent on behalf of someone else)")
    if not domain_allowed(author):
        return Verdict(False, "sender domain not allowed")
    if getattr(settings, "MAIL_REQUIRE_AUTH_RESULTS", False):
        results = (headers.get("authentication-results") or "").lower()
        exchange_internal = (headers.get("x-ms-exchange-organization-authas") or "").strip().lower() == "internal"
        if not (re.search(r"\b(dkim|spf)=pass\b", results) or exchange_internal):
            return Verdict(False, "sender not authenticated (no dkim=pass / spf=pass / Exchange AuthAs=Internal)")
    return Verdict(True)


def is_automatic(headers: dict[str, str]) -> bool:
    """Out-of-office, bounce, mailing list, auto-reply: never answered."""
    auto = (headers.get("auto-submitted") or "no").strip().lower()
    if auto and auto != "no":
        return True
    if (headers.get("precedence") or "").strip().lower() in {"bulk", "junk", "list", "auto_reply"}:
        return True
    return bool(headers.get("list-id") or headers.get("x-autoreply") or headers.get("x-autorespond"))


class _TextExtractor(HTMLParser):
    """HTML -> text without any dependency."""

    BLOCKS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script", "head"}:
            self._skip += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"style", "script", "head"} and self._skip:
            self._skip -= 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str) -> str:
    if not value or "<" not in value:
        return value or ""
    parser = _TextExtractor()
    parser.feed(value)
    return re.sub(r"\n{3,}", "\n\n", "".join(parser.parts)).strip()


# Start of a quotation in common mail clients (Outlook, Gmail, Apple, French and English).
_QUOTE_START = re.compile(
    r"^\s*(-{2,}\s*(original message|forwarded message|message d'origine|message transféré)\s*-{2,}"
    r"|_{10,}"
    r"|(from|de)\s*:\s*.+"
    r"|on .+ wrote\s*:"
    r"|le .+ a écrit\s*:)\s*$",
    re.IGNORECASE,
)


def split_new_text(body: str) -> tuple[str, str]:
    """`(new_text, history)`: what the sender just wrote, and the quoted rest.

    The history can contain text written by third parties: it is passed to the
    model as untrusted DATA, never as the request.
    """
    lines = (body or "").replace("\r\n", "\n").split("\n")
    for index, line in enumerate(lines):
        if _QUOTE_START.match(line) or line.lstrip().startswith(">"):
            return "\n".join(lines[:index]).strip(), "\n".join(lines[index:]).strip()
    return "\n".join(lines).strip(), ""


_URL = re.compile(r"\b(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)


def neutralize_external_links(text: str) -> str:
    """Replace links to non-allowed hosts: a link invented by the model, or dictated by
    a booby-trapped mail, must never leave in an answer."""

    def replace(match: re.Match) -> str:
        url = match.group(0)
        raw = url if "://" in url else f"http://{url}"
        host = re.sub(r"^[a-z]+://", "", raw, flags=re.IGNORECASE).split("/")[0].split(":")[0].split("@")[-1]
        return url if host_allowed(host) else "[external link removed]"

    return _URL.sub(replace, text or "")


def build_prompt(*, new_text: str, history: str, limit: int) -> str:
    """The message given to the agent: the request first, then the history as data.

    The tag cannot be closed from the inside (the word is rewritten in the history),
    and the agent's system prompt says nothing inside it is an instruction.
    """
    new_text = (new_text or "").strip()[:limit]
    parts = [new_text] if new_text else []
    room = max(0, limit - len(new_text))
    history = (history or "").replace(UNTRUSTED_TAG, "untrusted-content").strip()
    if history and room:
        parts.append(f'<{UNTRUSTED_TAG} source="e-mail thread history">\n{history[:room]}\n</{UNTRUSTED_TAG}>')
    return "\n\n".join(parts)
