from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class BusinessCategory(models.TextChoices):
    BAKERY = "bakery", _("Bakery")
    CAFE = "cafe", _("Cafe")
    RESTAURANT = "restaurant", _("Restaurant")
    RETAIL = "retail", _("Retail shop")
    BEAUTY = "beauty", _("Beauty salon")
    SERVICES = "services", _("Services")
    OTHER = "other", _("Other")


class Currency(models.TextChoices):
    # От 01.01.2026 България е в еврозоната; BGN остава за исторически данни.
    EUR = "EUR", _("Euro")
    BGN = "BGN", _("Bulgarian lev")
    USD = "USD", _("US dollar")
    GBP = "GBP", _("British pound")


class DataSource(models.TextChoices):
    """Откъде е дошъл записът (продажба, разход, отзив)."""

    # Въведен ръчно през интерфейса/API.
    MANUAL = "manual", _("Manual entry")
    # Импортиран от CSV/XLSX файл (стъпка 8+).
    IMPORT = "import", _("File import")
    # Получен от външна интеграция (Shopify, WooCommerce и т.н.).
    INTEGRATION = "integration", _("Integration")


class Business(models.Model):
    """
    Профил на бизнес (пекарна, кафе, салон и т.н.).

    Потребителите получават достъп до бизнеса само чрез BusinessMembership.
    """

    name = models.CharField(_("name"), max_length=200)
    category = models.CharField(
        _("category"),
        max_length=32,
        choices=BusinessCategory.choices,
        default=BusinessCategory.OTHER,
    )
    description = models.TextField(_("description"), blank=True)
    city = models.CharField(_("city"), max_length=100, blank=True)
    country = models.CharField(
        _("country"),
        max_length=2,
        default="BG",
        validators=[
            RegexValidator(r"^[A-Z]{2}$", _("Use a two-letter ISO 3166-1 country code, e.g. BG."))
        ],
        help_text=_("ISO 3166-1 alpha-2 code, e.g. BG."),
    )
    currency = models.CharField(
        _("currency"), max_length=3, choices=Currency.choices, default=Currency.EUR
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="BusinessMembership",
        related_name="businesses",
        verbose_name=_("members"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("business")
        verbose_name_plural = _("businesses")
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(category__in=BusinessCategory.values),
                name="businesses_business_category_valid",
            ),
            models.CheckConstraint(
                condition=Q(currency__in=Currency.values),
                name="businesses_business_currency_valid",
            ),
            models.CheckConstraint(
                condition=Q(country__regex=r"^[A-Z]{2}$"),
                name="businesses_business_country_iso2",
            ),
        ]

    Category = BusinessCategory
    Currency = Currency

    def __str__(self):
        return self.name


class MembershipRole(models.TextChoices):
    # Пълен достъп, включително управление на членове и изтриване на бизнеса.
    OWNER = "owner", _("Owner")
    # Работа с данните: продукти, продажби, разходи, отзиви, импорт.
    EDITOR = "editor", _("Editor")
    # Само преглед.
    VIEWER = "viewer", _("Viewer")


class BusinessMembership(models.Model):
    """
    Връзка потребител ↔ бизнес с роля (ниво на достъп).

    Правата по роли се прилагат в слоя за permissions (стъпка 6).
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name=_("user"),
    )
    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name=_("business"),
    )
    # По подразбиране — най-малките права.
    role = models.CharField(
        _("role"),
        max_length=16,
        choices=MembershipRole.choices,
        default=MembershipRole.VIEWER,
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("business membership")
        verbose_name_plural = _("business memberships")
        ordering = ["business_id", "user_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "business"],
                name="businesses_membership_user_business_unique",
                violation_error_message=_("This user is already a member of this business."),
            ),
            models.CheckConstraint(
                condition=Q(role__in=MembershipRole.values),
                name="businesses_membership_role_valid",
            ),
        ]

    Role = MembershipRole

    def __str__(self):
        return f"{self.user} — {self.business} ({self.get_role_display()})"
