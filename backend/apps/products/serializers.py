from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.products.models import Product


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "description",
            "category",
            "selling_price",
            "unit_cost",
            "is_active",
            "source",
            "import_batch",
            "created_at",
            "updated_at",
        )
        # source/import_batch: при ръчно въвеждане винаги "manual"/null; импортът ги задава сам.
        read_only_fields = ("id", "source", "import_batch", "created_at", "updated_at")

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError(_("This field may not be blank."))
        # Уникалност без значение от главни/малки букви, в рамките на бизнеса от URL.
        business = self.context["business"]
        duplicates = Product.objects.filter(business=business, name__iexact=value)
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(
                _("A product with this name already exists in this business.")
            )
        return value
