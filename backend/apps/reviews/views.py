"""
API на отзивите: /api/businesses/{business_pk}/reviews/
и анализът им: /api/businesses/{business_pk}/reviews/analysis/

Четене — viewer+, запис и нов анализ — editor+.
"""
from datetime import timedelta

from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.ai_engine.api import AIAnalysisSerializer, ai_error_response
from apps.ai_engine.models import AIAnalysis

from apps.businesses.filters import DateRangeFilterMixin, parse_choice, parse_date, parse_int
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import DataSource
from apps.businesses.pagination import BusinessDataPagination
from apps.reviews.models import Review
from apps.reviews.serializers import ReviewSerializer
from services.ai.errors import AIError
from services.ai.reviews import MIN_REVIEWS_WITH_TEXT, NotEnoughReviews, analyze_reviews
from services.analytics.periods import Period

# Период на анализа по подразбиране и най-дълъг допустим (дни).
DEFAULT_ANALYSIS_DAYS = 90
MAX_ANALYSIS_DAYS = 365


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


class ReviewAnalysisViewSet(BusinessScopedMixin, viewsets.ReadOnlyModelViewSet):
    """
    POST .../reviews/analysis/ {"date_from"?, "date_to"?} — нов анализ (editor+).
        Без дати — последните 90 дни; най-много 365 дни.
    GET  .../reviews/analysis/ — предишните анализи (viewer+), най-новите първи.
    GET  .../reviews/analysis/{id}/
    """

    queryset = AIAnalysis.objects.filter(analysis_type=AIAnalysis.Type.REVIEW_ANALYSIS)
    serializer_class = AIAnalysisSerializer
    pagination_class = BusinessDataPagination
    http_method_names = ["get", "post", "head", "options"]

    def get_period(self, data) -> Period:
        params = {name: str(data[name]) for name in ("date_from", "date_to") if data.get(name) is not None}
        date_from = parse_date(params, "date_from")
        date_to = parse_date(params, "date_to") or timezone.localdate()
        if date_from is None:
            date_from = date_to - timedelta(days=DEFAULT_ANALYSIS_DAYS - 1)
        if date_from > date_to:
            raise ValidationError({"date_to": [_("date_to must be on or after date_from.")]})
        period = Period(date_from, date_to)
        if period.days > MAX_ANALYSIS_DAYS:
            raise ValidationError(
                {"date_from": [_("The period cannot be longer than %(days)s days.") % {"days": MAX_ANALYSIS_DAYS}]}
            )
        return period

    def create(self, request, *args, **kwargs):
        period = self.get_period(request.data)
        try:
            analysis = analyze_reviews(business=self.business, user=request.user, period=period)
        except NotEnoughReviews as exc:
            return Response(
                {
                    "error_code": exc.code,
                    "detail": _("At least %(min)s reviews with text are needed for the analysis.")
                    % {"min": MIN_REVIEWS_WITH_TEXT},
                    "reviews_with_text": exc.found,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except AIError as exc:
            return ai_error_response(exc)
        return Response(self.get_serializer(analysis).data, status=status.HTTP_201_CREATED)
