"""
API за анализ: /api/businesses/{business_pk}/analytics/...

Само четене (GET), роля viewer и нагоре; чужд бизнес → 404.

Общи параметри (дни по Europe/Sofia, включително):
    ?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
Без двете дати — последните 30 дни, включително днес. Само date_from — до днес;
само date_to — 30 дни, завършващи на date_to.

Ценовият асистент (pricing) само изчислява: и симулаторът (POST) не записва
нищо, затова е достъпен и за viewer.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.businesses.filters import parse_choice, parse_date, parse_int
from apps.analytics.serializers import PriceSimulationSerializer, PricingQuerySerializer
from apps.businesses.mixins import BusinessScopedMixin
from services.analytics.health import health_score
from services.analytics.metrics import overview
from services.analytics.periods import (
    DEFAULT_PERIOD_DAYS,
    MAX_DAYS_FOR_GRANULARITY,
    MAX_PERIOD_DAYS,
    Granularity,
    Period,
)
from services.analytics.pricing import pricing_overview, simulate_price
from services.analytics.products import DEFAULT_TOP_LIMIT, MAX_TOP_LIMIT, ProductOrdering, top_products
from services.analytics.timeseries import sales_timeseries


def to_json(value):
    """
    Decimal → низ (както DecimalField в сериализаторите; JSONEncoder на DRF би дал float),
    date → YYYY-MM-DD.
    """
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: to_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(item) for item in value]
    return value


class AnalyticsView(BusinessScopedMixin, APIView):
    http_method_names = ["get", "head", "options"]
    # Най-дълъг допустим период за този endpoint.
    max_period_days = MAX_PERIOD_DAYS

    def get_period(self, params, max_days=None) -> Period:
        max_days = max_days or self.max_period_days
        date_from = parse_date(params, "date_from")
        date_to = parse_date(params, "date_to")
        if date_from is None and date_to is None:
            date_to = timezone.localdate()
        if date_to is None:
            date_to = max(date_from, timezone.localdate())
        if date_from is None:
            date_from = date_to - timedelta(days=DEFAULT_PERIOD_DAYS - 1)
        if date_from > date_to:
            raise ValidationError({"date_to": [_("date_to must be on or after date_from.")]})
        period = Period(date_from, date_to)
        if period.days > max_days:
            raise ValidationError(
                {"date_from": [_("The period cannot be longer than %(days)s days.") % {"days": max_days}]}
            )
        return period


class OverviewView(AnalyticsView):
    """GET .../analytics/overview/ — приходи, разходи, печалба, сравнение, пълнота на данните."""

    def get(self, request, *args, **kwargs):
        period = self.get_period(request.query_params)
        return Response(to_json(overview(self.business, period)))


class SalesTimeseriesView(AnalyticsView):
    """GET .../analytics/sales/?granularity=day|week|month (по подразбиране day)."""

    def get(self, request, *args, **kwargs):
        params = request.query_params
        granularity = parse_choice(params, "granularity", Granularity) or Granularity.DAY
        period = self.get_period(params, MAX_DAYS_FOR_GRANULARITY[granularity])
        return Response(to_json(sales_timeseries(self.business, period, granularity)))


class TopProductsView(AnalyticsView):
    """GET .../analytics/products/?limit=1..50&order_by=revenue|units|gross_profit"""

    def get(self, request, *args, **kwargs):
        params = request.query_params
        period = self.get_period(params)
        limit = parse_int(params, "limit", min_value=1, max_value=MAX_TOP_LIMIT) or DEFAULT_TOP_LIMIT
        order_by = parse_choice(params, "order_by", ProductOrdering) or ProductOrdering.REVENUE
        return Response(to_json(top_products(self.business, period, limit=limit, order_by=order_by)))


class HealthScoreView(AnalyticsView):
    """
    GET .../analytics/health-score/?date_from=&date_to=
    Business Health Score: обща оценка, компоненти с тегла и принос, фактори, пълнота на данните.
    """

    def get(self, request, *args, **kwargs):
        period = self.get_period(request.query_params)
        return Response(to_json(health_score(self.business, period)))


class PricingView(AnalyticsView):
    """
    GET .../analytics/pricing/?target_margin_pct=0..99.99 (по подразбиране 30)
        &include_inactive=true|false&order_by=margin|name|units
    Марж, надценка и цена за целевия марж за всеки продукт + продажбите за периода.
    """

    def get(self, request, *args, **kwargs):
        params = request.query_params
        period = self.get_period(params)
        query = PricingQuerySerializer(data=params)
        query.is_valid(raise_exception=True)
        return Response(to_json(pricing_overview(self.business, period, **query.validated_data)))


class PriceSimulationView(AnalyticsView):
    """
    POST .../analytics/pricing/simulate/
    {"product_id", "new_price", "unit_cost"?, "target_margin_pct"?, "date_from"?, "date_to"?}

    Само изчисление: цената на продукта не се променя, затова стига роля viewer.
    """

    http_method_names = ["post", "options"]

    def get_required_role(self, request):
        return self.read_role

    def post(self, request, *args, **kwargs):
        data = request.data
        # Датите идват в JSON тялото; parse_date очаква низове.
        period = self.get_period(
            {name: str(data[name]) for name in ("date_from", "date_to") if data.get(name) is not None}
        )
        serializer = PriceSimulationSerializer(data=data, context={"business": self.business})
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        result = simulate_price(
            self.business,
            values["product"],
            values["new_price"],
            period,
            target_margin_pct=values["target_margin_pct"],
            unit_cost=values.get("unit_cost"),
        )
        return Response(to_json(result))
