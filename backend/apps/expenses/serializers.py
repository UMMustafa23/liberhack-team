from rest_framework import serializers

from apps.expenses.models import Expense


class ExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expense
        fields = (
            "id", "category", "description", "amount", "expense_date", "source", "import_batch",
            "created_at", "updated_at",
        )
        # source/import_batch: при ръчно въвеждане винаги "manual"/null.
        read_only_fields = ("id", "source", "import_batch", "created_at", "updated_at")
