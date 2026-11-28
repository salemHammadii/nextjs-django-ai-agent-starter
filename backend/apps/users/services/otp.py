"""E-mail one-time-code (OTP) service.

Pure helpers + cache operations. Only used when `OTP_ENABLED=True`.
The code is hashed (SHA-256 + SECRET_KEY pepper) and never logged.
"""
import hashlib
import logging
import secrets

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

OTP_LENGTH = 6


def get_otp_ttl() -> int:
    return int(getattr(settings, "OTP_TTL", 300))


def get_otp_max_attempts() -> int:
    return int(getattr(settings, "OTP_MAX_ATTEMPTS", 3))


def get_otp_resend_cooldown() -> int:
    return int(getattr(settings, "OTP_RESEND_COOLDOWN", 60))


def generate_otp(length: int = OTP_LENGTH) -> str:
    """Numeric code of `length` digits (CSPRNG)."""
    return str(secrets.randbelow(10**length)).zfill(length)


def hash_otp(code: str) -> str:
    return hashlib.sha256(f"{code}{settings.SECRET_KEY}".encode()).hexdigest()


def _key(kind: str, user_id) -> str:
    return f"otp:{kind}:{user_id}"


def store_otp_hash(user_id, code_hash: str, ttl: int | None = None) -> None:
    ttl = ttl if ttl is not None else get_otp_ttl()
    cache.set(_key("code", user_id), code_hash, timeout=ttl)
    cache.set(_key("attempts", user_id), 0, timeout=ttl)


def get_stored_otp_hash(user_id) -> str | None:
    return cache.get(_key("code", user_id))


def increment_attempts(user_id) -> int:
    count = int(cache.get(_key("attempts", user_id)) or 0) + 1
    cache.set(_key("attempts", user_id), count, timeout=get_otp_ttl())
    return count


def is_locked(user_id, max_attempts: int | None = None) -> bool:
    max_attempts = max_attempts if max_attempts is not None else get_otp_max_attempts()
    return int(cache.get(_key("attempts", user_id)) or 0) >= max_attempts


def clear_otp(user_id) -> None:
    for kind in ("code", "attempts", "resend"):
        cache.delete(_key(kind, user_id))


def can_resend(user_id) -> bool:
    return cache.get(_key("resend", user_id)) is None


def mark_resent(user_id, cooldown: int | None = None) -> None:
    cache.set(_key("resend", user_id), 1, timeout=cooldown or get_otp_resend_cooldown())


def verify_otp_code(user_id, code: str) -> bool:
    """Compare against the stored hash; counts failed attempts."""
    if is_locked(user_id):
        return False
    stored = get_stored_otp_hash(user_id)
    if not stored:
        return False
    if not code or len(code) != OTP_LENGTH or not code.isdigit():
        increment_attempts(user_id)
        return False
    if secrets.compare_digest(hash_otp(code), stored):
        return True
    increment_attempts(user_id)
    return False


def send_otp_email(user, code: str) -> bool:
    """Send the code by e-mail. Returns True if the mail backend accepted it."""
    recipient = getattr(user, "email", "") or ""
    if not recipient:
        logger.warning("OTP e-mail: user %s has no e-mail", getattr(user, "id", "?"))
        return False

    product = settings.PRODUCT_NAME
    minutes = max(get_otp_ttl() // 60, 1)
    name = getattr(user, "username", "") or recipient
    message = (
        f"Hello {name},\n\n"
        f"Your {product} verification code is: {code}\n\n"
        f"It expires in {minutes} minutes. If you did not request it, ignore this e-mail.\n"
    )
    try:
        sent = send_mail(
            subject=f"{product} - your verification code",
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
    except Exception as exc:
        logger.error("OTP e-mail failed for user_id=%s: %s", getattr(user, "id", "?"), exc)
        return False
    return bool(sent)
