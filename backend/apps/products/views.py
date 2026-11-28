"""
API на продуктите: /api/businesses/{business_pk}/products/

Четене — всеки член (viewer+), запис — editor+ (вж. BusinessScopedMixin).
"""
from django.db.models import RestrictedError
from django.utils.translation import gettext_lazy as _
from rest_framework import status, viewsets
from rest_framework.response import Response

from apps.businesses.filters import QueryFilterMixin, parse_bool
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.pagination import BusinessDataPagination
from apps.products.models import Product
from apps.products.serializers import ProductSerializer


class ProductViewSet(QueryFilterMixin, BusinessScopedMixin, viewsets.ModelViewSet):
    """
    GET/POST .../products/ — филтри: is_active, category, search (по име).
    GET/PATCH/DELETE .../products/{id}/ — продукт с продажби не може да се изтрие (409).
    """

    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    pagination_class = BusinessDataPagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def apply_query_filters(self, queryset, params):
        is_active = parse_bool(params, "is_active")
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active)
        category = params.get("category", "").strip()
        if category:
            queryset = queryset.filter(category__iexact=category)
        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except RestrictedError:
            return Response(
                {"detail": _("This product has sales and cannot be deleted. Deactivate it instead.")},
                status=status.HTTP_409_CONFLICT,
            )
