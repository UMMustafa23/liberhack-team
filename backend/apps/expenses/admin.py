from django.contrib import admin

from apps.expenses.models import Expense


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("expense_date", "business", "category", "amount", "description", "source")
    list_filter = ("category", "source")
    search_fields = ("description", "business__name")
    autocomplete_fields = ("business",)
    list_select_related = ("business",)
    date_hierarchy = "expense_date"
    readonly_fields = ("import_batch", "created_at", "updated_at")
