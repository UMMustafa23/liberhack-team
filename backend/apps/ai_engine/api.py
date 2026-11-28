"""
Общи части за AI endpoint-ите (анализ на отзиви, AI Mentor, препоръки).

AI грешка → HTTP отговор {"error_code", "detail", "analysis_id"}:
- ai_rate_limited — 429 с Retry-After;
- ai_not_configured — 503;
- останалите (доставчик, невалиден или неподкрепен отговор) — 502.
"""
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers, status
from rest_framework.response import Response

from apps.ai_engine.models import AIAnalysis
from services.ai.errors import AIConfigurationError, AIError, AIRateLimitExceeded

ERROR_MESSAGES = {
    "ai_rate_limited": _("Too many AI requests. Please try again later."),
    "ai_not_configured": _("The AI service is not configured."),
    "ai_provider_error": _("The AI service is not available right now."),
    "ai_invalid_response": _("The AI service returned an invalid response."),
    "ai_ungrounded_response": _("The AI response used data that was not provided and was rejected."),
}


def ai_error_response(exc: AIError) -> Response:
    if isinstance(exc, AIRateLimitExceeded):
        http_status = status.HTTP_429_TOO_MANY_REQUESTS
    elif isinstance(exc, AIConfigurationError):
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        http_status = status.HTTP_502_BAD_GATEWAY
    body = {
        "error_code": exc.code,
        "detail": ERROR_MESSAGES.get(exc.code, ERROR_MESSAGES["ai_provider_error"]),
        "analysis_id": exc.analysis.pk if exc.analysis is not None else None,
    }
    response = Response(body, status=http_status)
    if isinstance(exc, AIRateLimitExceeded):
        response["Retry-After"] = str(exc.retry_after)
    return response


class AIAnalysisSerializer(serializers.ModelSerializer):
    """Резултатът и използваните показатели; входните текстове не се връщат."""

    period = serializers.SerializerMethodField()
    metrics = serializers.SerializerMethodField()

    class Meta:
        model = AIAnalysis
        fields = (
            "id", "analysis_type", "status", "period", "metrics", "result", "error_code", "model_name",
            "created_at",
        )
        read_only_fields = fields

    def get_period(self, obj):
        return (obj.input_snapshot or {}).get("period")

    def get_metrics(self, obj):
        return (obj.input_snapshot or {}).get("metrics")
