"""
API на отзивите: /api/businesses/{business_pk}/reviews/

Четене — viewer+, запис — editor+.
"""
from rest_framework import viewsets

from apps.businesses.filters import DateRangeFilterMixin, parse_choice, parse_int
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import DataSource
from apps.businesses.pagination import BusinessDataPagination
from apps.reviews.models import Review
from apps.reviews.serializers import ReviewSerializer


class ReviewViewSet(DateRangeFilterMixin, BusinessScopedMixin, viewsets.ModelViewSet):
    """
    GET/POST .../reviews/ — филтри: date_from, date_to (по review_date), rating, source.
    GET/PATCH/DELETE .../reviews/{id}/
    """

    queryset = Review.objects.all()
    serializer_class = ReviewSerializer
    pagination_class = BusinessDataPagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    date_filter_field = "review_date"

    def apply_query_filters(self, queryset, params):
        queryset = super().apply_query_filters(queryset, params)
        rating = parse_int(params, "rating", min_value=1, max_value=5)
        if rating is not None:
            queryset = queryset.filter(rating=rating)
        source = parse_choice(params, "source", DataSource)
        if source:
            queryset = queryset.filter(source=source)
        return queryset
