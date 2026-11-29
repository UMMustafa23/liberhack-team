"""
Препоръки: /api/businesses/{business_pk}/recommendations/...

POST  .../recommendations/generate/ {"date_from"?, "date_to"?} — нова генерация (editor+,
      защото харчи от лимита на LLM). Без дати — последните 30 дни, най-много 365 дни.
GET   .../recommendations/ — филтри: status (един или няколко през запетая, напр. new,accepted),
      priority, category; първо high, после най-новите.
GET   .../recommendations/{id}/
PATCH .../recommendations/{id}/ {"status"?, "status_comment"?} — editor+.
"""
from django.db.models import Case, IntegerField, Value, When
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.ai_engine.api import AIAnalysisSerializer, ai_error_response, parse_period
from apps.businesses.filters import parse_choice
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.pagination import BusinessDataPagination
from apps.recommendations.models import (
    PRIORITY_RANK,
    Recommendation,
    RecommendationCategory,
    RecommendationPriority,
    RecommendationStatus,
)
from apps.recommendations.serializers import RecommendationSerializer, RecommendationUpdateSerializer
from services.ai.errors import AIError
from services.ai.mentor import NoBusinessData
from services.ai.recommendations import NoSignals, generate_recommendations

DEFAULT_PERIOD_DAYS = 30
MAX_PERIOD_DAYS = 365

PRIORITY_ORDER = Case(
    *(When(priority=priority, then=Value(rank)) for priority, rank in PRIORITY_RANK.items()),
    output_field=IntegerField(),
)


def parse_statuses(params) -> list[str]:
    """?status=new или ?status=new,accepted; непознат статус → 400."""
    raw = params.get("status", "")
    values = [value.strip() for value in raw.split(",") if value.strip()]
    unknown = [value for value in values if value not in RecommendationStatus.values]
    if unknown:
        raise ValidationError(
            {"status": [_("Unknown value. Allowed: %(values)s.") % {"values": ", ".join(RecommendationStatus.values)}]}
        )
    return values


class RecommendationViewSet(
    BusinessScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Recommendation.objects.all()
    pagination_class = BusinessDataPagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset().alias(priority_order=PRIORITY_ORDER)
        if self.action == "list":
            params = self.request.query_params
            statuses = parse_statuses(params)
            if statuses:
                queryset = queryset.filter(status__in=statuses)
            for name, choices in (
                ("priority", RecommendationPriority),
                ("category", RecommendationCategory),
            ):
                value = parse_choice(params, name, choices)
                if value:
                    queryset = queryset.filter(**{name: value})
        return queryset.order_by("priority_order", "-created_at", "-id")

    def get_serializer_class(self):
        if self.action == "partial_update":
            return RecommendationUpdateSerializer
        return RecommendationSerializer

    def partial_update(self, request, *args, **kwargs):
        recommendation = self.get_object()
        serializer = RecommendationUpdateSerializer(recommendation, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data.get("status")
        if new_status is not None and new_status != recommendation.status:
            serializer.save(status_changed_by=request.user, status_changed_at=timezone.now())
        else:
            serializer.save()
        return Response(RecommendationSerializer(recommendation).data)

    @action(detail=False, methods=["post"])
    def generate(self, request, *args, **kwargs):
        period = parse_period(request.data, default_days=DEFAULT_PERIOD_DAYS, max_days=MAX_PERIOD_DAYS)
        try:
            analysis, recommendations = generate_recommendations(
                business=self.business, user=request.user, period=period
            )
        except NoBusinessData as exc:
            return Response(
                {
                    "error_code": exc.code,
                    "detail": _("Add sales or expenses first so that there is data to analyse."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except NoSignals as exc:
            return Response(
                {
                    "status": exc.code,
                    "detail": _("No problems were found in the data for this period."),
                    "analysis": None,
                    "recommendations": [],
                },
                status=status.HTTP_200_OK,
            )
        except AIError as exc:
            return ai_error_response(exc)
        return Response(
            {
                "status": "created",
                "analysis": AIAnalysisSerializer(analysis).data,
                "recommendations": RecommendationSerializer(recommendations, many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )
