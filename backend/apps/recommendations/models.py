from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.ai_engine.models import AIAnalysis
from apps.businesses.models import Business


class RecommendationCategory(models.TextChoices):
    PRICING = "pricing", _("Pricing")
    SALES = "sales", _("Sales")
    EXPENSES = "expenses", _("Expenses")
    PROFITABILITY = "profitability", _("Profitability")
    REVIEWS = "reviews", _("Customer reviews")
    DATA_QUALITY = "data_quality", _("Data quality")


class RecommendationPriority(models.TextChoices):
    HIGH = "high", _("High")
    MEDIUM = "medium", _("Medium")
    LOW = "low", _("Low")


class RecommendationStatus(models.TextChoices):
    NEW = "new", _("New")
    ACCEPTED = "accepted", _("Accepted")
    REJECTED = "rejected", _("Rejected")
    DONE = "done", _("Done")
    # Заменена от по-нова генерация, без да е разгледана.
    SUPERSEDED = "superseded", _("Superseded")


# Позволени смени на статуса. Връщане към new няма.
STATUS_TRANSITIONS = {
    RecommendationStatus.NEW: {RecommendationStatus.ACCEPTED, RecommendationStatus.REJECTED},
    RecommendationStatus.ACCEPTED: {RecommendationStatus.DONE},
    RecommendationStatus.REJECTED: set(),
    RecommendationStatus.DONE: set(),
    RecommendationStatus.SUPERSEDED: set(),
}

PRIORITY_RANK = {
    RecommendationPriority.HIGH: 1,
    RecommendationPriority.MEDIUM: 2,
    RecommendationPriority.LOW: 3,
}


class Recommendation(models.Model):
    """
    Препоръка за бизнеса. Проблемът (сигналът) и приоритетът се определят от
    Python код, текстът — от LLM. evidence съдържа реалните стойности на
    показателите и сигналите, на които се основава препоръката.
    """

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="recommendations",
        verbose_name=_("business"),
    )
    analysis = models.ForeignKey(
        AIAnalysis,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recommendations",
        verbose_name=_("analysis"),
    )
    category = models.CharField(_("category"), max_length=32, choices=RecommendationCategory.choices)
    priority = models.CharField(_("priority"), max_length=16, choices=RecommendationPriority.choices)
    title = models.CharField(_("title"), max_length=120)
    explanation = models.TextField(_("explanation"))
    action_steps = models.JSONField(_("action steps"), default=list)
    expected_impact = models.TextField(_("expected impact"), blank=True)
    evidence = models.JSONField(_("evidence"), encoder=DjangoJSONEncoder, default=dict)
    confidence = models.CharField(_("confidence"), max_length=16)
    is_hypothesis = models.BooleanField(_("is hypothesis"), default=False)
    period_start = models.DateField(_("period start"))
    period_end = models.DateField(_("period end"))
    status = models.CharField(
        _("status"), max_length=16, choices=RecommendationStatus.choices, default=RecommendationStatus.NEW
    )
    status_comment = models.TextField(_("status comment"), blank=True)
    status_changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("status changed by"),
    )
    status_changed_at = models.DateTimeField(_("status changed at"), null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("recommendation")
        verbose_name_plural = _("recommendations")
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(category__in=RecommendationCategory.values), name="recommendation_category_valid"
            ),
            models.CheckConstraint(
                condition=Q(priority__in=RecommendationPriority.values), name="recommendation_priority_valid"
            ),
            models.CheckConstraint(
                condition=Q(status__in=RecommendationStatus.values), name="recommendation_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(period_end__gte=models.F("period_start")), name="recommendation_period_valid"
            ),
        ]
        indexes = [
            models.Index(fields=["business", "status", "-created_at"], name="recommendation_status_idx"),
        ]

    Category = RecommendationCategory
    Priority = RecommendationPriority
    Status = RecommendationStatus

    def __str__(self):
        return f"{self.title} — {self.business}"

    def can_change_to(self, status: str) -> bool:
        return status in STATUS_TRANSITIONS[RecommendationStatus(self.status)]
