"""Auth API tests: login, me, refresh, logout, OTP toggle, LDAP toggle."""
import re

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from apps.users.models import LoginAttempt, User

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
LOGOUT_URL = "/api/v1/auth/logout"
ME_URL = "/api/v1/auth/me"
VERIFY_URL = "/api/v1/auth/2fa/verify"


@pytest.fixture(autouse=True)
def _clear_cache():
    """DRF throttles and OTP state live in the cache: purge between tests."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def admin(db) -> User:
    return User.objects.create_user(username="admin", email="admin@example.com", password="Student12345")


def _login(client, identifier="admin", password="Student12345"):
    return client.post(LOGIN_URL, {"identifier": identifier, "password": password}, format="json")


class TestLogin:
    def test_login_by_username_returns_tokens(self, client, admin):
        response = _login(client)
        assert response.status_code == 200
        assert {"access", "refresh", "user"} <= set(response.data)
        assert response.data["user"]["username"] == "admin"

    def test_login_by_email_is_case_insensitive(self, client, admin):
        assert _login(client, identifier="ADMIN@example.com").status_code == 200

    def test_wrong_password_is_401_and_audited(self, client, admin):
        response = _login(client, password="nope")
        assert response.status_code == 401
        assert response.data["code"] == "invalid_credentials"
        assert LoginAttempt.objects.filter(identifier="admin", success=False).count() == 1

    def test_superuser_is_blocked_on_the_api(self, client):
        User.objects.create_superuser(username="root", email="root@example.com", password="Root12345")
        response = _login(client, identifier="root", password="Root12345")
        assert response.status_code == 403
        assert response.data["code"] == "superuser_blocked"

    def test_inactive_account_is_403(self, client, admin):
        admin.is_active = False
        admin.save()
        assert _login(client).status_code == 403

    def test_brute_force_is_throttled_per_account(self, client, admin):
        statuses = [_login(client, password="bad").status_code for _ in range(7)]
        assert 429 in statuses


class TestSession:
    def test_me_requires_authentication(self, client):
        assert client.get(ME_URL).status_code in (401, 403)

    def test_me_with_access_token(self, client, admin):
        access = _login(client).data["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        response = client.get(ME_URL)
        assert response.status_code == 200
        assert response.data["email"] == "admin@example.com"

    def test_refresh_rotates_and_logout_blacklists(self, client, admin):
        tokens = _login(client).data
        rotated = client.post(REFRESH_URL, {"refresh": tokens["refresh"]}, format="json")
        assert rotated.status_code == 200
        assert rotated.data["refresh"] != tokens["refresh"]

        client.credentials(HTTP_AUTHORIZATION=f"Bearer {rotated.data['access']}")
        assert client.post(LOGOUT_URL, {"refresh": rotated.data["refresh"]}, format="json").status_code == 200
        cache.clear()  # drop the grace-window copy of the rotation
        client.credentials()
        assert client.post(REFRESH_URL, {"refresh": rotated.data["refresh"]}, format="json").status_code == 401


class TestOtpToggle:
    def test_otp_is_off_by_default(self, client, admin):
        assert "requires_2fa" not in _login(client).data

    @override_settings(OTP_ENABLED=True)
    def test_otp_challenge_then_verify(self, client, admin):
        challenge = _login(client)
        assert challenge.status_code == 202
        assert challenge.data["requires_2fa"] is True

        code = re.search(r"code is: (\d{6})", mail.outbox[0].body).group(1)
        verified = client.post(
            VERIFY_URL, {"temp_token": challenge.data["temp_token"], "code": code}, format="json"
        )
        assert verified.status_code == 200
        assert "access" in verified.data

    @override_settings(OTP_ENABLED=True)
    def test_wrong_otp_is_rejected(self, client, admin):
        challenge = _login(client)
        response = client.post(
            VERIFY_URL, {"temp_token": challenge.data["temp_token"], "code": "000000"}, format="json"
        )
        assert response.status_code == 401
        assert response.data["code"] == "invalid_otp"

    @override_settings(OTP_ENABLED=True)
    def test_otp_without_email_fails_closed(self, client):
        User.objects.create_user(username="noemail", password="Student12345")
        response = _login(client, identifier="noemail")
        assert response.status_code == 403
        assert response.data["code"] == "two_fa_email_missing"
