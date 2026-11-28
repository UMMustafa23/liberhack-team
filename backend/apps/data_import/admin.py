from django.contrib import admin

from apps.data_import.models import ImportBatch


@admin.register(ImportBatch)
class ImportBatchAdmin(admin.ModelAdmin):
    """
    Само преглед: импортите се създават през API (там са проверките на файла).
    Полето file не се показва — файлът е в частното хранилище и няма URL.
    """

    list_display = ("file_name", "business", "data_type", "file_type", "status", "row_count", "created_at")
    list_filter = ("status", "data_type", "file_type")
    search_fields = ("file_name", "business__name")
    list_select_related = ("business",)
    date_hierarchy = "created_at"
    fields = (
        "business",
        "uploaded_by",
        "data_type",
        "file_name",
        "file_type",
        "file_size",
        "sha256",
        "status",
        "columns",
        "column_mapping",
        "row_count",
        "imported_records",
        "rejected_records",
        "error_message",
        "validation_report",
        "validated_at",
        "completed_at",
        "created_at",
        "updated_at",
    )
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
