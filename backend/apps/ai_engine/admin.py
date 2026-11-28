from django.contrib import admin

from apps.ai_engine.models import AIAnalysis, MentorConversation


@admin.register(AIAnalysis)
class AIAnalysisAdmin(admin.ModelAdmin):
    """Само преглед: анализите се създават от services/ai."""

    list_display = ("created_at", "business", "analysis_type", "status", "model_name", "error_code")
    list_filter = ("analysis_type", "status", "provider")
    search_fields = ("business__name",)
    list_select_related = ("business",)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(MentorConversation)
class MentorConversationAdmin(admin.ModelAdmin):
    """Само преглед: беседите се създават от AI Mentor."""

    list_display = ("updated_at", "business", "created_by", "title")
    search_fields = ("business__name",)
    list_select_related = ("business", "created_by")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
