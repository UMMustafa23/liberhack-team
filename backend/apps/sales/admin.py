from django.contrib import admin

from apps.sales.models import Sale


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    # Проверката "продуктът е от същия бизнес" е в Sale.clean().
    list_display = ("sold_at", "business", "product", "quantity", "unit_price", "total_amount", "source")
    list_filter = ("source",)
    search_fields = ("product__name", "business__name")
    autocomplete_fields = ("business", "product")
    list_select_related = ("business", "product")
    date_hierarchy = "sold_at"
    readonly_fields = ("total_amount", "import_batch", "created_at", "updated_at")
