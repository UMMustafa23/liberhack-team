from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business, DataSource

# Парите са Decimal (никога float): до 9 999 999 999.99 във валутата на бизнеса.
MONEY = {"max_digits": 12, "decimal_places": 2}


class Product(models.Model):
    """
    Продукт или услуга на бизнеса.

    Цените са във валутата на бизнеса (Business.currency).
    unit_cost е null, когато себестойността не е известна — това НЕ е 0.
    """

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="products",
        verbose_name=_("business"),
    )
    name = models.CharField(_("name"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    # Свободен текст: категориите са различни за всеки бизнес (хляб, торти, кафе...).
    category = models.CharField(_("category"), max_length=100, blank=True)
    selling_price = models.DecimalField(
        _("selling price"), **MONEY, validators=[MinValueValidator(0)]
    )
    unit_cost = models.DecimalField(
        _("unit cost"),
        **MONEY,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text=_("Leave empty if the cost is unknown."),
    )
    # Неактивен продукт не се предлага, но историята на продажбите му остава.
    is_active = models.BooleanField(_("active"), default=True)
    source = models.CharField(
        _("source"), max_length=16, choices=DataSource.choices, default=DataSource.MANUAL
    )
    # Импортът, от който е дошъл записът (null — ръчно въведен или импортът е изтрит).
    import_batch = models.ForeignKey(
        "data_import.ImportBatch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
        verbose_name=_("import batch"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("product")
        verbose_name_plural = _("products")
        ordering = ["name", "id"]
        constraints = [
            # Едно име = един продукт в бизнеса (нужно и за съпоставяне при импорт).
            models.UniqueConstraint(
                Lower("name"),
                "business",
                name="products_product_business_name_unique",
                violation_error_message=_("A product with this name already exists in this business."),
            ),
            models.CheckConstraint(
                condition=Q(selling_price__gte=0),
                name="products_product_selling_price_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(unit_cost__isnull=True) | Q(unit_cost__gte=0),
                name="products_product_unit_cost_non_negative",
            ),
            models.CheckConstraint(condition=Q(source__in=DataSource.values), name="products_product_source_valid"),
        ]
        indexes = [
            models.Index(fields=["business", "is_active"], name="products_business_active_idx"),
        ]

    def __str__(self):
        return self.name
