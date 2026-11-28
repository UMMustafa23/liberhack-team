"""Сериализатори на препоръките."""
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.recommendations.models import Recommendation, RecommendationStatus

MAX_COMMENT_LENGTH = 1000


class RecommendationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Recommendation
        fields = (
            "id", "analysis", "category", "priority", "title", "explanation", "action_steps",
            "expected_impact", "evidence", "confidence", "is_hypothesis", "period_start", "period_end",
            "status", "status_comment", "status_changed_by", "status_changed_at", "created_at", "updated_at",
        )
        read_only_fields = fields


class RecommendationUpdateSerializer(serializers.ModelSerializer):
    """PATCH: смяна на статуса (по STATUS_TRANSITIONS) и/или коментар."""

    status = serializers.ChoiceField(choices=RecommendationStatus.choices, required=False)
    status_comment = serializers.CharField(max_length=MAX_COMMENT_LENGTH, allow_blank=True, required=False)

    class Meta:
        model = Recommendation
        fields = ("status", "status_comment")

    def validate_status(self, value):
        if value != self.instance.status and not self.instance.can_change_to(value):
            raise serializers.ValidationError(
                _("The status cannot be changed from %(old)s to %(new)s.")
                % {"old": self.instance.status, "new": value}
            )
        return value
