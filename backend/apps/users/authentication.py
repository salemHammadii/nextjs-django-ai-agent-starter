"""JWT authentication with global invalidation and a maximum session length."""

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

from .services.auth_sessions import session_still_valid, token_matches_current_generation


class StarterJWTAuthentication(JWTAuthentication):
    """Rejects revoked generations and ended sessions."""

    def get_user(self, validated_token):
        if not token_matches_current_generation(validated_token):
            raise AuthenticationFailed("Session invalidated. Please sign in again.", code="global_logout")
        if not session_still_valid(validated_token):
            raise AuthenticationFailed("Session expired. Please sign in again.", code="session_max")
        return super().get_user(validated_token)
