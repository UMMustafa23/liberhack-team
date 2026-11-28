"""URL адреси: /api/businesses/{business_pk}/expenses/..."""
from django.urls import path

from apps.expenses.views import ExpenseViewSet

app_name = "expenses"

expense_list = ExpenseViewSet.as_view({"get": "list", "post": "create"})
expense_detail = ExpenseViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"})

urlpatterns = [
    path("", expense_list, name="expense-list"),
    path("<int:pk>/", expense_detail, name="expense-detail"),
]
