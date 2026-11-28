"""
API на продажбите: /api/businesses/{business_pk}/sales/

Четене — viewer+, запис — editor+.
"""
from rest_framework import viewsets

from apps.businesses.filters import DateRangeFilterMixin, parse_choice, parse_int
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import DataSource
from apps.businesses.pagination import BusinessDataPagination
from apps.sales.models import Sale
from apps.sales.serializers import SaleSerializer


class SaleViewSet(DateRangeFilterMixin, BusinessScopedMixin, viewsets.ModelViewSet):
    """
    GET/POST .../sales/ — филтри: date_from, date_to (по sold_at, местно време), product, source.
    GET/PATCH/DELETE .../sales/{id}/
    """

    queryset = Sale.objects.select_related("product")
    serializer_class = SaleSerializer
    pagination_class = BusinessDataPagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    date_filter_field = "sold_at"

    def apply_query_filters(self, queryset, params):
        queryset = super().apply_query_filters(queryset, params)
        product = parse_int(params, "product", min_value=1)
        if product is not None:
            queryset = queryset.filter(product_id=product)
        source = parse_choice(params, "source", DataSource)
        if source:
            queryset = queryset.filter(source=source)
        return queryset
