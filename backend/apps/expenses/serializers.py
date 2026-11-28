from rest_framework import serializers

from apps.expenses.models import Expense


class ExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expense
        fields = ("id", "category", "description", "amount", "expense_date", "source", "created_at", "updated_at")
        # source: при ръчно въвеждане винаги "manual".
        read_only_fields = ("id", "source", "created_at", "updated_at")
