from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class User(AbstractUser):
    """Custom user: log in with e-mail OR username.

    Roles are carried by Django groups (`auth_group`), not by a column.
    """

    # Optional and unique: NULL in DB so several accounts may have no e-mail
    # ("" is normalised to None on save).
    email = models.EmailField(_("email address"), unique=True, null=True, blank=True, default=None)

    REQUIRED_FIELDS: list[str] = []

    # Per-user opt-in for e-mail OTP; only effective when OTP_ENABLED is True.
    is_2fa_enabled = models.BooleanField(default=False)

    class Meta:
        ordering = ["username"]

    def __str__(self) -> str:
        return self.username or self.email or f"user-{self.pk}"

    def save(self, *args, **kwargs):
        if not self.email:
            self.email = None
        super().save(*args, **kwargs)


class LoginAttempt(TimeStampedModel):
    """Audit of login attempts: IP, user agent, success."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="login_attempts",
    )
    identifier = models.CharField(max_length=150, help_text="Username or e-mail tried")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    success = models.BooleanField(default=False)
    attempted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-attempted_at"]

    def __str__(self) -> str:
        status = "OK" if self.success else "FAIL"
        return f"{self.identifier} {status} @ {self.attempted_at:%Y-%m-%d %H:%M}"


class AuthSecurityState(models.Model):
    """Global JWT generation: bumping it invalidates every session at once."""

    singleton_key = models.CharField(max_length=50, unique=True, default="global")
    token_generation = models.PositiveBigIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="auth_security_changes",
    )

    def __str__(self) -> str:
        return f"Global generation {self.token_generation}"


class AuthSecurityEvent(models.Model):
    """Immutable trace of global session invalidations."""

    action = models.CharField(max_length=50, default="LOGOUT_ALL")
    generation = models.PositiveBigIntegerField()
    tokens_blacklisted = models.PositiveIntegerField(default=0)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="auth_security_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.action} - generation {self.generation}"
