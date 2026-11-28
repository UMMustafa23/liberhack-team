"""Сериализатори за Auth API: регистрация, вход, профил и пароли."""
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.accounts.models import normalize_email_address

User = get_user_model()


def run_password_validators(password: str, user, field: str = "password") -> None:
    """Пуска AUTH_PASSWORD_VALIDATORS и връща грешките към конкретното поле."""
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({field: list(exc.messages)})


class UserSerializer(serializers.ModelSerializer):
    """Публичните данни на текущия потребител (GET/PATCH /api/auth/me/)."""

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "created_at", "updated_at")
        # Имейлът е логин — не се сменя през профила.
        read_only_fields = ("id", "email", "created_at", "updated_at")


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    # В модела имената не са задължителни, но при регистрация се изискват.
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)

    default_error_messages = {
        "email_taken": _("A user with this email address already exists."),
        "password_mismatch": _("The two password fields didn't match."),
    }

    def validate_email(self, value):
        email = normalize_email_address(value)
        if User.objects.filter(email__iexact=email).exists():
            self.fail("email_taken")
        return email

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError(
                {"password_confirm": [self.error_messages["password_mismatch"]]}
            )
        # Временен (незапазен) потребител — за UserAttributeSimilarityValidator.
        candidate = User(
            email=attrs["email"], first_name=attrs["first_name"], last_name=attrs["last_name"]
        )
        run_password_validators(attrs["password"], candidate)
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError:
            # Две едновременни регистрации с един имейл: втората спира на
            # UniqueConstraint в базата.
            raise serializers.ValidationError({"email": [self.error_messages["email_taken"]]})


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    default_error_messages = {
        # Едно и също съобщение за грешен имейл, грешна парола и неактивен
        # профил — не разкриваме кои имейли съществуват.
        "invalid_credentials": _("Invalid email or password."),
    }

    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            email=normalize_email_address(attrs["email"]),
            password=attrs["password"],
        )
        if user is None:
            self.fail("invalid_credentials")
        attrs["user"] = user
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    new_password_confirm = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=128
    )

    default_error_messages = {
        "wrong_password": _("Your current password was entered incorrectly."),
        "password_mismatch": _("The two password fields didn't match."),
    }

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            self.fail("wrong_password")
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": [self.error_messages["password_mismatch"]]}
            )
        run_password_validators(attrs["new_password"], self.context["request"].user, "new_password")
        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return user


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def get_user(self):
        """Връща потребителя, на когото може да се изпрати писмо, или None."""
        email = normalize_email_address(self.validated_data["email"])
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        # Като PasswordResetForm на Django: без писмо при неизползваема парола.
        if user is None or not user.has_usable_password():
            return None
        return user


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    new_password_confirm = serializers.CharField(
        write_only=True, trim_whitespace=False, max_length=128
    )

    default_error_messages = {
        # Едно съобщение за невалиден uid, невалиден и изтекъл токен.
        "invalid_link": _("The password reset link is invalid or has expired."),
        "password_mismatch": _("The two password fields didn't match."),
    }

    def _get_user(self, uid):
        try:
            pk = force_str(urlsafe_base64_decode(uid))
            return User.objects.get(pk=pk, is_active=True)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist, DjangoValidationError):
            return None

    def validate(self, attrs):
        user = self._get_user(attrs["uid"])
        # Токенът зависи от хеша на паролата и last_login, затова става
        # невалиден след първото успешно използване.
        if user is None or not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError({"token": [self.error_messages["invalid_link"]]})
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError(
                {"new_password_confirm": [self.error_messages["password_mismatch"]]}
            )
        run_password_validators(attrs["new_password"], user, "new_password")
        attrs["user"] = user
        return attrs

    def save(self, **kwargs):
        user = self.validated_data["user"]
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        return user
