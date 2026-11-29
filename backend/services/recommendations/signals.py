"""
Сигнали за препоръките: проблемите на бизнеса, намерени с Python код (без LLM).

Всеки сигнал има стабилен id, категория, важност (severity) и metric_keys —
ключовете в metrics, на които се основава. Моделът само обяснява сигналите;
приоритетът на препоръката е най-високата важност на сигналите ѝ.

Източници:
- ценовият асистент (pricing_overview): продукти под себестойността и под целевия марж;
- компонентите на Business Health Score под NEGATIVE_BELOW точки
  (под LOW_SCORE точки — high), отрицателна нетна печалба — винаги high;
- пълнотата на данните: продадени продукти без себестойност, липсващи разходи;
- последният успешен анализ на отзиви (до REVIEW_ANALYSIS_MAX_AGE_DAYS дни):
  оплаквания с severity high/medium.
"""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.ai_engine.models import AIAnalysis
from apps.recommendations.models import PRIORITY_RANK, RecommendationCategory, RecommendationPriority
from services.analytics.health import NEGATIVE_BELOW, HealthComponent
from services.analytics.pricing import PricingStatus

# Под толкова точки слабият компонент на Health Score е с висок приоритет.
LOW_SCORE = Decimal("20")
REVIEW_ANALYSIS_MAX_AGE_DAYS = 90
# Колко продукта / оплаквания се подават в подробностите на един сигнал.
MAX_DETAIL_ITEMS = 5

HIGH = RecommendationPriority.HIGH
MEDIUM = RecommendationPriority.MEDIUM
LOW = RecommendationPriority.LOW

# Компонент на Health Score → (id на сигнала, категория, ключове от metrics).
HEALTH_SIGNALS = {
    HealthComponent.SALES: ("irregular_sales", RecommendationCategory.SALES, ["health_sales_value"]),
    HealthComponent.EXPENSES: (
        "expenses_outpace_revenue",
        RecommendationCategory.EXPENSES,
        ["health_expenses_value", "expenses_total_change_pct", "revenue_change_pct"],
    ),
    HealthComponent.PROFITABILITY: (
        "low_net_margin",
        RecommendationCategory.PROFITABILITY,
        ["net_margin_pct", "net_profit"],
    ),
    HealthComponent.SALES_TREND: (
        "revenue_decline",
        RecommendationCategory.SALES,
        ["revenue", "revenue_previous", "revenue_change_pct"],
    ),
    HealthComponent.CUSTOMER_RATING: (
        "low_customer_rating",
        RecommendationCategory.REVIEWS,
        ["health_customer_rating_value"],
    ),
}


def _signal(signal_id, category, severity, metric_keys, details=None) -> dict:
    return {
        "id": signal_id,
        "category": str(category),
        "severity": str(severity),
        "metric_keys": metric_keys,
        "details": details or {},
    }


def _product(item: dict) -> dict:
    return {
        "name": item["name"],
        "price": item["price"],
        "unit_cost": item["unit_cost"],
        "gross_margin_pct": item["gross_margin_pct"],
        "target_price": item["target_price"],
        "units_sold": item["history"]["units_sold"],
    }


def pricing_signals(pricing: dict, metrics: dict) -> list[dict]:
    by_status = pricing["summary"]["by_status"]
    metrics["pricing_target_margin_pct"] = pricing["target_margin_pct"]
    metrics["products_below_cost"] = by_status[PricingStatus.BELOW_COST]
    metrics["products_below_target_margin"] = by_status[PricingStatus.BELOW_TARGET]

    signals = []
    for status, signal_id, severity, keys in (
        (PricingStatus.BELOW_COST, "price_below_cost", HIGH, ["products_below_cost"]),
        (
            PricingStatus.BELOW_TARGET,
            "margin_below_target",
            MEDIUM,
            ["products_below_target_margin", "pricing_target_margin_pct"],
        ),
    ):
        products = [_product(item) for item in pricing["results"] if item["status"] == status]
        if products:
            signals.append(
                _signal(
                    signal_id,
                    RecommendationCategory.PRICING,
                    severity,
                    keys,
                    {"products": products[:MAX_DETAIL_ITEMS]},
                )
            )
    return signals


def health_signals(health: dict, metrics: dict) -> list[dict]:
    signals = []
    for component in health["components"]:
        name = HealthComponent(component["component"])
        metrics[f"health_{name.value}_value"] = component["value"]
        if not component["available"] or component["score"] >= NEGATIVE_BELOW:
            continue
        signal_id, category, keys = HEALTH_SIGNALS[name]
        severity = HIGH if component["score"] < LOW_SCORE else MEDIUM
        if name == HealthComponent.PROFITABILITY and (metrics.get("net_profit") or 0) < 0:
            severity = HIGH
        signals.append(_signal(signal_id, category, severity, [*keys, f"health_{name.value}_score"]))
    return signals


def data_signals(completeness: dict, metrics: dict) -> list[dict]:
    metrics["products_without_cost"] = completeness["products_without_cost"]
    metrics["sold_products_without_cost"] = completeness["sold_products_without_cost"]
    signals = []
    if completeness["products_without_cost"]:
        severity = MEDIUM if completeness["sold_products_without_cost"] else LOW
        signals.append(
            _signal(
                "missing_unit_costs",
                RecommendationCategory.DATA_QUALITY,
                severity,
                ["products_without_cost", "sold_products_without_cost", "cost_coverage_pct"],
            )
        )
    if completeness["has_sales"] and not completeness["has_expenses"]:
        signals.append(_signal("no_expenses_recorded", RecommendationCategory.DATA_QUALITY, LOW, ["revenue"]))
    return signals


def review_signals(business, metrics: dict) -> list[dict]:
    since = timezone.now() - timedelta(days=REVIEW_ANALYSIS_MAX_AGE_DAYS)
    analysis = (
        AIAnalysis.objects.filter(
            business=business,
            analysis_type=AIAnalysis.Type.REVIEW_ANALYSIS,
            status=AIAnalysis.Status.SUCCESS,
            created_at__gte=since,
        )
        .order_by("-created_at", "-id")
        .first()
    )
    if analysis is None:
        return []
    complaints = [
        {
            "title": item["title"],
            "severity": item["severity"],
            "mention_count": item.get("mention_count"),
            "suggested_action": item["suggested_action"],
        }
        for item in analysis.result.get("complaints", [])
        if item["severity"] in (HIGH, MEDIUM)
    ]
    if not complaints:
        return []
    metrics["review_complaints"] = len(complaints)
    severity = HIGH if any(item["severity"] == HIGH for item in complaints) else MEDIUM
    return [
        _signal(
            "review_complaints",
            RecommendationCategory.REVIEWS,
            severity,
            ["review_complaints"],
            {
                "analysis_id": analysis.pk,
                "analysis_period": analysis.input_snapshot.get("period"),
                "complaints": complaints[:MAX_DETAIL_ITEMS],
            },
        )
    ]


def collect_signals(business, *, summary: dict, health: dict, pricing: dict, metrics: dict) -> list[dict]:
    """
    Всички сигнали, от най-важните към по-маловажните. Допълва metrics с
    показателите, които сигналите цитират.
    """
    signals = [
        *pricing_signals(pricing, metrics),
        *health_signals(health, metrics),
        *data_signals(summary["data_completeness"], metrics),
        *review_signals(business, metrics),
    ]
    signals.sort(key=lambda signal: PRIORITY_RANK[RecommendationPriority(signal["severity"])])
    return signals
