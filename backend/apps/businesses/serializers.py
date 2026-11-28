"""Сериализатори за API на бизнесите и участниците."""
from django.contrib.auth import get_user_model
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.businesses.models import Business, BusinessMembership

User = get_user_model()


class UpperCaseCharField(serializers.CharField):
    """Приема "bg" и го записва като "BG" (валидаторите виждат вече главни букви)."""

    def to_internal_value(self, data):
        return super().to_internal_value(data).upper()


class BusinessSerializer(serializers.ModelSerializer):
    country = UpperCaseCharField(
        label=_("country"),
        max_length=2,
        required=False,
        validators=[
            RegexValidator(r"^[A-Z]{2}$", _("Use a two-letter ISO 3166-1 country code, e.g. BG."))
        ],
    )
    # Ролята на текущия потребител в бизнеса (за UI: какво да показва).
    my_role = serializers.CharField(read_only=True)

    class Meta:
        model = Business
        fields = (
            "id",
            "name",
            "category",
            "description",
            "city",
            "country",
            "currency",
            "my_role",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "my_role", "created_at", "updated_at")


class MemberUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name")
        read_only_fields = fields


class BusinessMemberSerializer(serializers.ModelSerializer):
    """Участник в бизнеса. През API може да се сменя само ролята."""

    user = MemberUserSerializer(read_only=True)

    class Meta:
        model = BusinessMembership
        fields = ("id", "user", "role", "created_at")
        read_only_fields = ("id", "user", "created_at")
