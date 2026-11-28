from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business, DataSource


class Review(models.Model):
    """
    Отзив на клиент: оценка 1–5 и текст (по избор).

    Име/контакт на автора нарочно не се пазят — минимум лични данни,
    особено защото текстовете по-късно се анализират от AI.
    """

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="reviews",
        verbose_name=_("business"),
    )
    rating = models.PositiveSmallIntegerField(
        _("rating"), validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    review_text = models.TextField(_("review text"), blank=True)
    review_date = models.DateField(_("review date"))
    source = models.CharField(
        _("source"), max_length=16, choices=DataSource.choices, default=DataSource.MANUAL
    )
    # Импортът, от който е дошъл записът (null — ръчно въведен или импортът е изтрит).
    import_batch = models.ForeignKey(
        "data_import.ImportBatch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
        verbose_name=_("import batch"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("review")
        verbose_name_plural = _("reviews")
        ordering = ["-review_date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5), name="reviews_review_rating_1_5"
            ),
            models.CheckConstraint(condition=Q(source__in=DataSource.values), name="reviews_review_source_valid"),
        ]
        indexes = [
            models.Index(fields=["business", "review_date"], name="reviews_business_date_idx"),
        ]

    def __str__(self):
        return f"{self.rating}★ ({self.review_date})"
