from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.products.models import Product
from apps.sales.models import Sale


class SaleSerializer(serializers.ModelSerializer):
    # queryset-ът се ограничава до продуктите на бизнеса от URL (вж. __init__):
    # чужд продукт → 400 "не съществува", без да се разкрива, че го има.
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.none())
    product_name = serializers.CharField(source="product.name", read_only=True)
    # По избор: ако липсва при създаване, се взима selling_price на продукта.
    unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )

    class Meta:
        model = Sale
        fields = (
            "id",
            "product",
            "product_name",
            "quantity",
            "unit_price",
            "total_amount",
            "sold_at",
            "source",
            "import_batch",
            "created_at",
            "updated_at",
        )
        # source/import_batch: при ръчно въвеждане винаги "manual"/null; импортът ги задава сам.
        read_only_fields = (
            "id", "product_name", "total_amount", "source", "import_batch", "created_at", "updated_at",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        business = self.context.get("business")
        if business is not None:
            self.fields["product"].queryset = Product.objects.filter(business=business)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance is None and attrs.get("unit_price") is None:
            attrs["unit_price"] = attrs["product"].selling_price
        if "unit_price" in attrs and attrs["unit_price"] is None:
            raise serializers.ValidationError({"unit_price": [_("This field may not be null.")]})
        return attrs
