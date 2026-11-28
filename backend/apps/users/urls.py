from django.urls import path

from .views import CustomTokenRefreshView, LoginView, LogoutView, MeView, Resend2FAView, Verify2FAView

urlpatterns = [
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("auth/2fa/verify", Verify2FAView.as_view(), name="auth-2fa-verify"),
    path("auth/2fa/send", Resend2FAView.as_view(), name="auth-2fa-send"),
    path("auth/refresh", CustomTokenRefreshView.as_view(), name="auth-refresh"),
    path("auth/logout", LogoutView.as_view(), name="auth-logout"),
    path("auth/me", MeView.as_view(), name="auth-me"),
]
