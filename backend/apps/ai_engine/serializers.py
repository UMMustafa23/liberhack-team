"""Сериализатори на AI Mentor."""
from rest_framework import serializers

from apps.ai_engine.api import AIAnalysisSerializer
from apps.ai_engine.models import MentorConversation
from services.ai.mentor import MAX_QUESTION_LENGTH


class MentorAskSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=MAX_QUESTION_LENGTH)
    # Без него започва нова беседа.
    conversation_id = serializers.IntegerField(required=False, allow_null=True)


class MentorTurnSerializer(AIAnalysisSerializer):
    """Въпрос (след махане на личните данни) и отговорът или кодът на грешката."""

    question = serializers.SerializerMethodField()

    class Meta(AIAnalysisSerializer.Meta):
        fields = ("id", "question", "status", "period", "metrics", "result", "error_code", "created_at")
        read_only_fields = fields

    def get_question(self, obj):
        return (obj.input_snapshot or {}).get("question")


class MentorConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = MentorConversation
        fields = ("id", "title", "created_at", "updated_at")
        read_only_fields = fields


class MentorConversationDetailSerializer(MentorConversationSerializer):
    turns = serializers.SerializerMethodField()

    class Meta(MentorConversationSerializer.Meta):
        fields = (*MentorConversationSerializer.Meta.fields, "turns")
        read_only_fields = fields

    def get_turns(self, obj):
        turns = obj.turns.order_by("created_at", "id")
        return MentorTurnSerializer(turns, many=True, context=self.context).data
