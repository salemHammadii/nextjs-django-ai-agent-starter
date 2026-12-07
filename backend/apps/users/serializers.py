from rest_framework import serializers

from .models import User
from .roles import role_of


class LoginSerializer(serializers.Serializer):
    """Validates identifier (e-mail OR username) + password."""

    identifier = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate(self, attrs):
        identifier = attrs.get("identifier", "").strip()
        password = attrs.get("password", "")
        if not identifier or not password:
            raise serializers.ValidationError("Identifier and password are required.")
        attrs["identifier"] = identifier
        return attrs


class Verify2FASerializer(serializers.Serializer):
    temp_token = serializers.CharField()
    code = serializers.CharField(min_length=6, max_length=6)

    def validate_code(self, value):
        if not value.isdigit():
            raise serializers.ValidationError("The code must be 6 digits.")
        return value


class Resend2FASerializer(serializers.Serializer):
    temp_token = serializers.CharField()


class UserSerializer(serializers.ModelSerializer):
    """Profile returned by `/auth/me`."""

    groups = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "display_name",
            "groups",
            "role",
            "is_superuser",
            "is_active",
            "date_joined",
            "is_2fa_enabled",
        )
        read_only_fields = fields

    def get_groups(self, obj) -> list[str]:
        """Group names, plus `SUPERUSER` when the account bypasses permissions."""
        names = sorted(obj.groups.values_list("name", flat=True))
        if obj.is_superuser:
            names.append("SUPERUSER")
        return names

    def get_role(self, obj) -> str:
        """`"admin"` or `"reader"` (see `apps/users/roles.py`)."""
        return role_of(obj)

    def get_display_name(self, obj) -> str:
        full_name = f"{obj.first_name} {obj.last_name}".strip()
        return full_name or obj.username or obj.email or f"user-{obj.pk}"


# --- OpenAPI response schemas (views build the dicts by hand) ----------------


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserSerializer()


class TwoFactorChallengeSerializer(serializers.Serializer):
    requires_2fa = serializers.BooleanField()
    temp_token = serializers.CharField()
    expires_in = serializers.IntegerField()
    message = serializers.CharField()


class Resend2FAResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    temp_token = serializers.CharField()
    expires_in = serializers.IntegerField()


class LogoutRequestSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class LogoutResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
