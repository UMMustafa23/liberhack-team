"""Валидация на параметрите на ценовия асистент (query и тяло на заявката)."""
from decimal import Decimal

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.products.models import MONEY, Product
from services.analytics.pricing import DEFAULT_TARGET_MARGIN_PCT, PricingOrdering


def target_margin_field(**kwargs):
    # 0 ≤ x < 100, до 2 знака след запетаята: най-много 99.99.
    return serializers.DecimalField(
        max_digits=4,
        decimal_places=2,
        min_value=Decimal("0"),
        max_value=Decimal("99.99"),
        default=DEFAULT_TARGET_MARGIN_PCT,
        error_messages={
            "min_value": _("The target margin must be at least 0 and less than 100."),
            "max_value": _("The target margin must be at least 0 and less than 100."),
        },
        **kwargs,
    )


class PricingQuerySerializer(serializers.Serializer):
    """GET .../analytics/pricing/?target_margin_pct=&include_inactive=&order_by="""

    target_margin_pct = target_margin_field()
    include_inactive = serializers.BooleanField(default=False)
    order_by = serializers.ChoiceField(choices=PricingOrdering.choices, default=PricingOrdering.MARGIN)


class PriceSimulationSerializer(serializers.Serializer):
    """
    Тяло на POST .../analytics/pricing/simulate/.

    Продуктът се търси само в бизнеса от URL адреса (context["business"]),
    до който потребителят вече има достъп — чужд продукт е „не е намерен“.
    """

    product_id = serializers.IntegerField(min_value=1)
    new_price = serializers.DecimalField(**MONEY, min_value=Decimal("0"))
    # „Ами ако“ себестойност — само за изчислението, не се записва.
    unit_cost = serializers.DecimalField(**MONEY, min_value=Decimal("0"), required=False, allow_null=True)
    target_margin_pct = target_margin_field()

    def validate(self, attrs):
        product = Product.objects.filter(business=self.context["business"], pk=attrs["product_id"]).first()
        if product is None:
            raise serializers.ValidationError({"product_id": [_("Product not found in this business.")]})
        attrs["product"] = product
        return attrs
