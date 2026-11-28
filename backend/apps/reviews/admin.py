from django.contrib import admin

from apps.reviews.models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("review_date", "business", "rating", "source")
    list_filter = ("rating", "source")
    search_fields = ("review_text", "business__name")
    autocomplete_fields = ("business",)
    list_select_related = ("business",)
    date_hierarchy = "review_date"
    readonly_fields = ("import_batch", "created_at", "updated_at")
