from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business


class AnalysisType(models.TextChoices):
    BUSINESS_INSIGHTS = "business_insights", _("Business insights")
    REVIEW_ANALYSIS = "review_analysis", _("Review analysis")
    MENTOR = "mentor", _("AI mentor")
    RECOMMENDATIONS = "recommendations", _("Recommendations")


class AnalysisStatus(models.TextChoices):
    SUCCESS = "success", _("Success")
    FAILED = "failed", _("Failed")


class MentorConversation(models.Model):
    """
    Беседа с AI Mentor. Личната е: вижда я само авторът ѝ.
    Всеки въпрос с отговора е отделен AIAnalysis (analysis_type=mentor).
    """

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="mentor_conversations",
        verbose_name=_("business"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="mentor_conversations",
        verbose_name=_("created by"),
    )
    # Началото на първия въпрос (без лични данни).
    title = models.CharField(_("title"), max_length=120)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("mentor conversation")
        verbose_name_plural = _("mentor conversations")
        ordering = ["-updated_at", "-id"]
        indexes = [
            models.Index(fields=["business", "created_by", "-updated_at"], name="mentor_conv_business_user_idx"),
        ]

    def __str__(self):
        return f"{self.title} — {self.business}"


class AIAnalysis(models.Model):
    """
    Един извикан AI анализ: входните данни (без лични данни), проверения
    резултат и метаданни. Пазят се и неуспешните опити — за проследимост.
    Резултатите се пазят отделно от изходните данни (отзиви, продажби).
    """

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="ai_analyses",
        verbose_name=_("business"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_analyses",
        verbose_name=_("created by"),
    )
    # Само за AI Mentor: беседата, към която принадлежи въпросът.
    conversation = models.ForeignKey(
        MentorConversation,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="turns",
        verbose_name=_("conversation"),
    )
    analysis_type = models.CharField(_("analysis type"), max_length=32, choices=AnalysisType.choices)
    status = models.CharField(_("status"), max_length=16, choices=AnalysisStatus.choices)
    # Точно това, което е подадено на модела (след махане на личните данни).
    input_snapshot = models.JSONField(_("input snapshot"), encoder=DjangoJSONEncoder)
    # Резултатът след проверка на схемата; null при неуспех.
    result = models.JSONField(_("result"), encoder=DjangoJSONEncoder, null=True, blank=True)
    provider = models.CharField(_("provider"), max_length=32)
    model_name = models.CharField(_("model name"), max_length=100)
    input_tokens = models.PositiveIntegerField(_("input tokens"), null=True, blank=True)
    output_tokens = models.PositiveIntegerField(_("output tokens"), null=True, blank=True)
    duration_ms = models.PositiveIntegerField(_("duration (ms)"), null=True, blank=True)
    error_code = models.CharField(_("error code"), max_length=64, blank=True)
    # Подробности за грешката (напр. непознати числа); никога ключове или текст от доставчика.
    error_details = models.JSONField(_("error details"), encoder=DjangoJSONEncoder, null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("AI analysis")
        verbose_name_plural = _("AI analyses")
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(analysis_type__in=AnalysisType.values), name="ai_engine_analysis_type_valid"
            ),
            models.CheckConstraint(condition=Q(status__in=AnalysisStatus.values), name="ai_engine_analysis_status_valid"),
            models.CheckConstraint(
                condition=(Q(status=AnalysisStatus.SUCCESS) & Q(result__isnull=False) & Q(error_code=""))
                | (Q(status=AnalysisStatus.FAILED) & ~Q(error_code="")),
                name="ai_engine_analysis_result_matches_status",
            ),
            models.CheckConstraint(
                condition=(Q(analysis_type=AnalysisType.MENTOR) & Q(conversation__isnull=False))
                | (~Q(analysis_type=AnalysisType.MENTOR) & Q(conversation__isnull=True)),
                name="ai_engine_analysis_conversation_only_for_mentor",
            ),
        ]
        indexes = [
            models.Index(fields=["business", "analysis_type", "-created_at"], name="ai_analysis_business_type_idx"),
        ]

    Type = AnalysisType
    Status = AnalysisStatus

    def __str__(self):
        return f"{self.get_analysis_type_display()} — {self.business} ({self.created_at:%Y-%m-%d %H:%M})"
