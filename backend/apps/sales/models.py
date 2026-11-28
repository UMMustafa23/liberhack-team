from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business, DataSource
from apps.products.models import MONEY, Product

CENT = Decimal("0.01")


def compute_total(quantity: Decimal, unit_price: Decimal) -> Decimal:
    """total_amount = quantity × unit_price, закръглено до стотинка (ROUND_HALF_UP)."""
    return (quantity * unit_price).quantize(CENT, rounding=ROUND_HALF_UP)


class Sale(models.Model):
    """
    Продажба на продукт.

    total_amount винаги се изчислява от quantity × unit_price в save().
    Внимание: bulk_create() не вика save() — при масов импорт (стъпка 8+)
    total_amount трябва да се попълни с compute_total() преди записа.
    """

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="sales",
        verbose_name=_("business"),
    )
    # RESTRICT: продукт с продажби не може да се изтрие сам (историята е нужна за анализа),
    # но при изтриване на целия бизнес продажбите и продуктите се трият заедно.
    product = models.ForeignKey(
        Product,
        on_delete=models.RESTRICT,
        related_name="sales",
        verbose_name=_("product"),
    )
    # 3 знака след запетаята — за килограми, литри и т.н.
    quantity = models.DecimalField(
        _("quantity"),
        max_digits=12,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    unit_price = models.DecimalField(_("unit price"), **MONEY, validators=[MinValueValidator(0)])
    total_amount = models.DecimalField(_("total amount"), max_digits=14, decimal_places=2, editable=False)
    sold_at = models.DateTimeField(_("sold at"))
    source = models.CharField(
        _("source"), max_length=16, choices=DataSource.choices, default=DataSource.MANUAL
    )
    # Импортът, от който е дошъл записът (null — ръчно въведен или импортът е изтрит).
    import_batch = models.ForeignKey(
        "data_import.ImportBatch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales",
        verbose_name=_("import batch"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("sale")
        verbose_name_plural = _("sales")
        ordering = ["-sold_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="sales_sale_quantity_positive"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="sales_sale_unit_price_non_negative"),
            models.CheckConstraint(condition=Q(total_amount__gte=0), name="sales_sale_total_non_negative"),
            models.CheckConstraint(condition=Q(source__in=DataSource.values), name="sales_sale_source_valid"),
        ]
        indexes = [
            models.Index(fields=["business", "sold_at"], name="sales_business_sold_at_idx"),
        ]

    def __str__(self):
        return f"{self.product} × {self.quantity} ({self.sold_at:%Y-%m-%d})"

    def clean(self):
        super().clean()
        # Продуктът трябва да е от същия бизнес (за админ панела; API-то го проверява в сериализатора).
        if self.business_id and self.product_id and self.product.business_id != self.business_id:
            raise ValidationError({"product": _("The product belongs to a different business.")})

    def save(self, *args, **kwargs):
        if self.quantity is not None and self.unit_price is not None:
            self.total_amount = compute_total(Decimal(self.quantity), Decimal(self.unit_price))
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and {"quantity", "unit_price"} & set(update_fields):
                kwargs["update_fields"] = {*update_fields, "total_amount"}
        super().save(*args, **kwargs)
