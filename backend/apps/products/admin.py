from django.contrib import admin

from apps.products.models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "business", "category", "selling_price", "unit_cost", "is_active", "source")
    list_filter = ("is_active", "source")
    search_fields = ("name", "category", "business__name")
    autocomplete_fields = ("business",)
    list_select_related = ("business",)
    readonly_fields = ("import_batch", "created_at", "updated_at")
