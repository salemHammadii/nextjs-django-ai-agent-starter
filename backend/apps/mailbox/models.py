from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class ProcessedMail(TimeStampedModel):
    """Trace of an incoming mail: guarantees "exactly once", even after a restart.

    The watcher keeps no cursor: IMAP flags and this table decide what is new.
    Without the table, a restart (or a mail left unread) would replay the last
    mails and send the same answer twice. The key is the Internet Message-ID.
    """

    class Status(models.TextChoices):
        ANSWERED = "ANSWERED", "Answered"
        IGNORED = "IGNORED", "Ignored"  # automatic mail, unknown sender, quota...
        FAILED = "FAILED", "Failed"

    message_id = models.CharField(max_length=512, unique=True)
    sender = models.EmailField(blank=True)
    subject = models.CharField(max_length=512, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="processed_mails")
    status = models.CharField(max_length=10, choices=Status.choices)
    reason = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.sender} · {self.subject[:40]} · {self.status}"
