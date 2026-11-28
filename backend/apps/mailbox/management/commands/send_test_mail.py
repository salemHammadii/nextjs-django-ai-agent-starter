"""Drop a mail into the watched mailbox, to try the channel without a real mail client.

    uv run python manage.py send_test_mail admin@example.com "What can you do?"

It talks SMTP to MAIL_TEST_SMTP_HOST:PORT (GreenMail in docker compose, which delivers
to the same mailbox the watcher reads by IMAP). Then run `watch_mailbox --once` and read
the answer in Mailpit (http://localhost:8025).
"""
import smtplib
from email.message import EmailMessage

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Send a test mail to the watched mailbox."

    def add_arguments(self, parser):
        parser.add_argument("sender", help="From address: must belong to an active user in an allowed domain.")
        parser.add_argument("text", help="What you ask the agent.")
        parser.add_argument("--subject", default="Question for the assistant")

    def handle(self, *args, **options):
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = options["sender"], settings.MAIL_IMAP_USER, options["subject"]
        message.set_content(options["text"])
        with smtplib.SMTP(settings.MAIL_TEST_SMTP_HOST, settings.MAIL_TEST_SMTP_PORT, timeout=10) as smtp:
            smtp.send_message(message)
        self.stdout.write(self.style.SUCCESS(f"Sent to {settings.MAIL_IMAP_USER}. Now: manage.py watch_mailbox --once"))
