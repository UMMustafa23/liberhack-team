from django.contrib import admin

from apps.recommendations.models import Recommendation


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    """Само преглед: препоръките се създават от services/ai, а статусът се сменя през API."""

    list_display = ("created_at", "business", "priority", "category", "status", "title")
    list_filter = ("status", "priority", "category")
    search_fields = ("business__name", "title")
    list_select_related = ("business",)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
