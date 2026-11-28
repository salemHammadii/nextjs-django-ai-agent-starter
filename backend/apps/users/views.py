import logging
from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.utils import timezone as dj_timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.core.ip_client import ip_client, user_agent_client

from .backends import LDAPUnavailable
from .models import LoginAttempt
from .serializers import (
    LoginResponseSerializer,
    LoginSerializer,
    LogoutRequestSerializer,
    LogoutResponseSerializer,
    Resend2FAResponseSerializer,
    Resend2FASerializer,
    TwoFactorChallengeSerializer,
    UserSerializer,
    Verify2FASerializer,
)
from .services.auth_sessions import get_current_auth_generation, issue_token_pair
from .services.otp import (
    can_resend,
    clear_otp,
    generate_otp,
    get_otp_resend_cooldown,
    get_otp_ttl,
    get_stored_otp_hash,
    hash_otp,
    is_locked,
    mark_resent,
    send_otp_email,
    store_otp_hash,
    verify_otp_code,
)
from .services.rotation import rotate_refresh
from .throttles import ClientIPScopedRateThrottle, LoginIdentifierThrottle, RefreshThrottle

User = get_user_model()
logger = logging.getLogger(__name__)


def _error(message: str, code: str, http_status: int) -> Response:
    return Response({"error": message, "code": code}, status=http_status)


def _record_attempt(identifier: str, request, *, success: bool, user=None) -> None:
    LoginAttempt.objects.create(
        identifier=identifier,
        ip_address=ip_client(request) or None,
        user_agent=user_agent_client(request),
        success=success,
        user=user,
    )


def _is_2fa_required(user) -> bool:
    """OTP is off unless `OTP_ENABLED=True`.

    When on, every account is challenged (`OTP_REQUIRED_FOR_ALL=True`, default)
    or only accounts with the `is_2fa_enabled` flag.
    """
    if not getattr(settings, "OTP_ENABLED", False):
        return False
    return bool(getattr(settings, "OTP_REQUIRED_FOR_ALL", True) or user.is_2fa_enabled)


def _signing_key() -> str:
    return getattr(settings, "JWT_SIGNING_KEY", settings.SECRET_KEY)


def _create_temp_token(user_id) -> str:
    """Short-lived JWT (purpose=2fa) bridging password check and OTP check."""
    now = datetime.now(timezone.utc)
    payload = {
        "user_id": user_id,
        "purpose": "2fa",
        "auth_generation": get_current_auth_generation(),
        "iat": now,
        "exp": now + timedelta(seconds=get_otp_ttl()),
    }
    return jwt.encode(payload, _signing_key(), algorithm="HS256")


def _verify_temp_token(token: str):
    """The user id carried by a valid temp token, else None."""
    if not token:
        return None
    try:
        payload = jwt.decode(token, _signing_key(), algorithms=["HS256"])
        if payload.get("purpose") != "2fa" or payload.get("auth_generation") != get_current_auth_generation():
            return None
        return payload.get("user_id")
    except jwt.InvalidTokenError:
        return None


def _send_new_code(user) -> int:
    ttl = get_otp_ttl()
    code = generate_otp()
    store_otp_hash(user.id, hash_otp(code), ttl=ttl)
    send_otp_email(user, code)
    return ttl


def _token_response(user) -> Response:
    access, refresh = issue_token_pair(user)
    return Response({"access": access, "refresh": refresh, "user": UserSerializer(user).data})


@extend_schema(
    request=LoginSerializer,
    responses={200: LoginResponseSerializer, 202: TwoFactorChallengeSerializer},
)
class LoginView(APIView):
    """POST /api/v1/auth/login: e-mail OR username + password; handles OTP when enabled."""

    permission_classes = [AllowAny]
    throttle_classes = [ClientIPScopedRateThrottle, LoginIdentifierThrottle]
    throttle_scope = "login"

    @method_decorator(csrf_exempt)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"]

        try:
            user = authenticate(request, username=identifier, password=serializer.validated_data["password"])
        except LDAPUnavailable:
            return _error(
                "Authentication service temporarily unavailable. Try again shortly.",
                "auth_backend_unavailable",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if user is None:
            _record_attempt(identifier, request, success=False)
            return _error("Invalid credentials.", "invalid_credentials", status.HTTP_401_UNAUTHORIZED)

        if user.is_superuser:  # superusers sign in through /admin/ only
            _record_attempt(identifier, request, success=False, user=user)
            return _error("Superusers must sign in through /admin/.", "superuser_blocked", status.HTTP_403_FORBIDDEN)

        if not user.is_active:
            _record_attempt(identifier, request, success=False, user=user)
            return _error("Account disabled.", "inactive", status.HTTP_403_FORBIDDEN)

        # The password is correct: the login is real even if OTP is still pending.
        user.last_login = dj_timezone.now()
        user.save(update_fields=["last_login"])
        _record_attempt(identifier, request, success=True, user=user)

        if not _is_2fa_required(user):
            return _token_response(user)

        if not user.email:  # fail closed: never silently downgrade to password-only
            return _error("OTP is enabled but this account has no e-mail.", "two_fa_email_missing", status.HTTP_403_FORBIDDEN)
        if is_locked(user.id):
            return _error("Too many OTP attempts. Try again later.", "otp_locked", status.HTTP_429_TOO_MANY_REQUESTS)
        ttl = _send_new_code(user)
        return Response(
            {
                "requires_2fa": True,
                "temp_token": _create_temp_token(user.id),
                "expires_in": ttl,
                "message": "Verification code sent by e-mail.",
            },
            status=status.HTTP_202_ACCEPTED,
        )


def _user_from_temp_token(temp_token: str):
    """`(user, None)` or `(None, error response)`."""
    user_id = _verify_temp_token(temp_token)
    if not user_id:
        return None, _error("2FA session expired or invalid. Sign in again.", "invalid_temp_token", status.HTTP_401_UNAUTHORIZED)
    user = User.objects.filter(id=user_id, is_active=True).first()
    if user is None:
        return None, _error("User not found.", "user_not_found", status.HTTP_404_NOT_FOUND)
    return user, None


@extend_schema(request=Verify2FASerializer, responses={200: LoginResponseSerializer})
class Verify2FAView(APIView):
    """POST /api/v1/auth/2fa/verify: OTP + temp_token -> JWT."""

    permission_classes = [AllowAny]
    throttle_classes = [ClientIPScopedRateThrottle]
    throttle_scope = "2fa"

    @method_decorator(csrf_exempt)
    def post(self, request):
        serializer = Verify2FASerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, error = _user_from_temp_token(serializer.validated_data["temp_token"])
        if error:
            return error

        if is_locked(user.id):
            return _error("Too many attempts. Code locked.", "otp_locked", status.HTTP_429_TOO_MANY_REQUESTS)
        if not get_stored_otp_hash(user.id):
            return _error("Code expired. Request a new one.", "otp_expired", status.HTTP_410_GONE)
        if not verify_otp_code(user.id, serializer.validated_data["code"]):
            if is_locked(user.id):
                clear_otp(user.id)
                return _error("Too many attempts. Sign in again.", "otp_locked", status.HTTP_429_TOO_MANY_REQUESTS)
            return _error("Invalid code.", "invalid_otp", status.HTTP_401_UNAUTHORIZED)

        clear_otp(user.id)
        return _token_response(user)


@extend_schema(request=Resend2FASerializer, responses={200: Resend2FAResponseSerializer})
class Resend2FAView(APIView):
    """POST /api/v1/auth/2fa/send: sends a new OTP."""

    permission_classes = [AllowAny]
    throttle_classes = [ClientIPScopedRateThrottle]
    throttle_scope = "2fa"

    @method_decorator(csrf_exempt)
    def post(self, request):
        serializer = Resend2FASerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, error = _user_from_temp_token(serializer.validated_data["temp_token"])
        if error:
            return error

        cooldown = get_otp_resend_cooldown()
        if not can_resend(user.id):
            return _error(f"Wait {cooldown}s before resending.", "resend_cooldown", status.HTTP_429_TOO_MANY_REQUESTS)
        if is_locked(user.id):
            return _error("Too many attempts. Try again later.", "otp_locked", status.HTTP_429_TOO_MANY_REQUESTS)

        ttl = _send_new_code(user)
        mark_resent(user.id, cooldown=cooldown)
        return Response({"message": "New code sent.", "temp_token": _create_temp_token(user.id), "expires_in": ttl})


@extend_schema(request=LogoutRequestSerializer, responses={200: LogoutResponseSerializer})
class LogoutView(APIView):
    """POST /api/v1/auth/logout: blacklists the refresh token."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return _error("Refresh token required.", "missing_refresh", status.HTTP_400_BAD_REQUEST)
        try:
            RefreshToken(refresh_token).blacklist()
        except TokenError:
            return _error("Invalid or already blacklisted token.", "invalid_token", status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Signed out."})


@extend_schema(responses=UserSerializer)
class MeView(APIView):
    """GET /api/v1/auth/me: the current user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class GenerationAwareRefreshSerializer(TokenRefreshSerializer):
    """Rotation with generation check, session cap and grace window."""

    def validate(self, attrs):
        return rotate_refresh(attrs["refresh"])


class CustomTokenRefreshView(TokenRefreshView):
    _serializer_class = "apps.users.views.GenerationAwareRefreshSerializer"
    # Counted per user, not per IP: behind the BFF the IP is shared.
    throttle_classes = [RefreshThrottle]
