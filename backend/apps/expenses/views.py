"""
API на разходите: /api/businesses/{business_pk}/expenses/

Четене — viewer+, запис — editor+.
"""
from rest_framework import viewsets

from apps.businesses.filters import DateRangeFilterMixin, parse_choice
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import DataSource
from apps.businesses.pagination import BusinessDataPagination
from apps.expenses.models import Expense, ExpenseCategory
from apps.expenses.serializers import ExpenseSerializer


class ExpenseViewSet(DateRangeFilterMixin, BusinessScopedMixin, viewsets.ModelViewSet):
    """
    GET/POST .../expenses/ — филтри: date_from, date_to (по expense_date), category, source.
    GET/PATCH/DELETE .../expenses/{id}/
    """

    queryset = Expense.objects.all()
    serializer_class = ExpenseSerializer
    pagination_class = BusinessDataPagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    date_filter_field = "expense_date"

    def apply_query_filters(self, queryset, params):
        queryset = super().apply_query_filters(queryset, params)
        category = parse_choice(params, "category", ExpenseCategory)
        if category:
            queryset = queryset.filter(category=category)
        source = parse_choice(params, "source", DataSource)
        if source:
            queryset = queryset.filter(source=source)
        return queryset
