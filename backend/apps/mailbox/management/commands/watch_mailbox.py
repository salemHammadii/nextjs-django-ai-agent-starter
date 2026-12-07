"""Watch the mailbox and answer incoming mails through the agent.

    uv run python manage.py watch_mailbox            # forever
    uv run python manage.py watch_mailbox --once     # one cycle (debug, cron)
    uv run python manage.py watch_mailbox --check    # probe the mailbox (exit 0 / 1)
    uv run python manage.py watch_mailbox --poll 10  # override MAIL_POLL_SECONDS

A failing mailbox is retried with an exponential back-off (10 s, 20 s, ... 5 min):
a mail server restart must not turn into a log flood or a ban for hammering it.
"""
import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from apps.mailbox.processing import poll_once
from apps.mailbox.transports import get_transport

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Watch the mailbox and answer incoming mails through the agent."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one cycle and stop.")
        parser.add_argument("--check", action="store_true", help="Only test the connection (exit code 0 / 1).")
        parser.add_argument("--poll", type=int, default=None, help="Seconds between cycles (default MAIL_POLL_SECONDS).")

    def handle(self, *args, **options):
        try:
            transport = get_transport()
        except (ValueError, ImportError) as exc:
            raise CommandError(str(exc)) from exc

        if options["check"]:
            try:
                transport.check()
            except Exception as exc:
                raise CommandError(f"Mailbox unreachable ({settings.MAIL_TRANSPORT}): {exc}") from exc
            self.stdout.write(self.style.SUCCESS(f"Mailbox OK ({settings.MAIL_TRANSPORT})."))
            return

        poll = int(options["poll"] or settings.MAIL_POLL_SECONDS)
        where = _mailbox_label()
        if options["once"]:
            self.stdout.write(f"Checking the mailbox once ({where})...")
        else:
            self.stdout.write(self.style.SUCCESS(f"Watching the mailbox ({where}, every {poll}s). Ctrl+C to stop."))

        failures = 0
        while True:
            try:
                seen = poll_once(transport)
                if seen:
                    self.stdout.write(f"[{time.strftime('%H:%M:%S')}] {seen} mail(s) handled.")
                failures = 0
            except KeyboardInterrupt:
                self.stdout.write("\nStopped.")
                return
            except Exception as exc:
                failures += 1
                delay = min(settings.MAIL_BACKOFF_INITIAL_SECONDS * 2 ** (failures - 1), settings.MAIL_BACKOFF_MAX_SECONDS)
                logger.exception("Mailbox cycle failed (%s): next attempt in %ds", type(exc).__name__, delay)
                if options["once"]:
                    raise CommandError(str(exc)) from exc
                time.sleep(delay)
                continue
            finally:
                connections.close_all()  # long-lived process: give the DB connection back

            if options["once"]:
                # Say it even when there was nothing: a silent command looks like a broken one.
                if not seen:
                    self.stdout.write(
                        "No new mail. (In Docker the mail-watcher service polls every few seconds: "
                        "it has probably answered already. Results: Django admin > Processed mails; replies: Mailpit.)"
                    )
                return
            time.sleep(poll)


def _mailbox_label() -> str:
    """`imap assistant@example.com on greenmail:3143`: tells at once WHICH mailbox is polled."""
    if settings.MAIL_TRANSPORT == "imap":
        return f"imap {settings.MAIL_IMAP_USER} on {settings.MAIL_IMAP_HOST}:{settings.MAIL_IMAP_PORT}"
    return settings.MAIL_TRANSPORT
