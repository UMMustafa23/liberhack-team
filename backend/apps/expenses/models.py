from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business, DataSource
from apps.products.models import MONEY


class ExpenseCategory(models.TextChoices):
    INGREDIENTS = "ingredients", _("Ingredients and materials")
    RENT = "rent", _("Rent")
    SALARIES = "salaries", _("Salaries")
    UTILITIES = "utilities", _("Utilities")
    MARKETING = "marketing", _("Marketing")
    EQUIPMENT = "equipment", _("Equipment")
    DELIVERY = "delivery", _("Delivery")
    TAXES = "taxes", _("Taxes and fees")
    OTHER = "other", _("Other")


class Expense(models.Model):
    """Разход на бизнеса. Сумата е във валутата на бизнеса и е винаги > 0."""

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="expenses",
        verbose_name=_("business"),
    )
    category = models.CharField(
        _("category"), max_length=32, choices=ExpenseCategory.choices, default=ExpenseCategory.OTHER
    )
    description = models.CharField(_("description"), max_length=255, blank=True)
    amount = models.DecimalField(_("amount"), **MONEY, validators=[MinValueValidator(Decimal("0.01"))])
    expense_date = models.DateField(_("expense date"))
    source = models.CharField(
        _("source"), max_length=16, choices=DataSource.choices, default=DataSource.MANUAL
    )
    # Импортът, от който е дошъл записът (null — ръчно въведен или импортът е изтрит).
    import_batch = models.ForeignKey(
        "data_import.ImportBatch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="expenses",
        verbose_name=_("import batch"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    Category = ExpenseCategory

    class Meta:
        verbose_name = _("expense")
        verbose_name_plural = _("expenses")
        ordering = ["-expense_date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="expenses_expense_amount_positive"),
            models.CheckConstraint(
                condition=Q(category__in=ExpenseCategory.values), name="expenses_expense_category_valid"
            ),
            models.CheckConstraint(condition=Q(source__in=DataSource.values), name="expenses_expense_source_valid"),
        ]
        indexes = [
            models.Index(fields=["business", "expense_date"], name="expenses_business_date_idx"),
        ]

    def __str__(self):
        return f"{self.get_category_display()}: {self.amount} ({self.expense_date})"
