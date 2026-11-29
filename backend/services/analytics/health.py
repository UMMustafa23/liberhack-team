"""
Business Health Score (стъпка 13): прозрачна формула, без LLM.

Всеки компонент получава 0–100 точки линейно между два прага:
    score = (value − bad) / (good − bad) × 100, ограничено до [0; 100].
bad дава 0 точки, good — 100. Ако good < bad (по-малко е по-добре), формулата
е същата — посоката идва от самите прагове.

Компоненти (периодът е като в overview; предходният е със същата дължина):
- sales           — редовност: % от работните дни (Business.working_days) с продажби;
- expenses        — контрол на разходите: ръст на разходите − ръст на приходите (п.п.);
- profitability   — нетен марж: net_margin_pct = (revenue − expenses) / revenue × 100;
- sales_trend     — динамика: промяна на приходите спрямо предходния период, %;
- customer_rating — средна оценка от отзивите за периода (минимум min_reviews броя).

Компонент без достатъчно данни е null (не 0): изключва се, а теглото му се
разпределя пропорционално между останалите:
    effective_weight_i = weight_i / Σ weight_налични × 100
    contribution_i     = score_i × weight_i / Σ weight_налични
    overall            = Σ contribution_i
Пълнота на данните = Σ weight_налични / Σ weight_всички × 100 (първоначалните тегла).
Под min_completeness_pct резултатът е insufficient_data и overall = null.

Теглата и праговете се задават в settings.HEALTH_SCORE (вж. config/settings.py).
"""
import copy
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.db.models import Avg, Count, Min
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.reviews.models import Review
from apps.sales.models import Sale
from services.analytics.metrics import daily_sales, period_metrics
from services.analytics.numbers import HUNDRED, compare
from services.analytics.periods import Period

SCORE_STEP = Decimal("0.1")
RATING_STEP = Decimal("0.01")
ZERO = Decimal("0")


class HealthComponent(models.TextChoices):
    SALES = "sales", _("Sales regularity")
    EXPENSES = "expenses", _("Expense control")
    PROFITABILITY = "profitability", _("Profitability")
    SALES_TREND = "sales_trend", _("Sales trend")
    CUSTOMER_RATING = "customer_rating", _("Customer rating")


class HealthStatus(models.TextChoices):
    GOOD = "good", _("Good condition")
    NEEDS_IMPROVEMENT = "needs_improvement", _("Needs improvement")
    HIGH_RISK = "high_risk", _("High risk")
    INSUFFICIENT_DATA = "insufficient_data", _("Insufficient data")


# Какво измерва всеки компонент и в какви единици (за UI).
METRICS = {
    HealthComponent.SALES: ("active_working_days_pct", "percent"),
    HealthComponent.EXPENSES: ("expense_growth_gap_pp", "percentage_points"),
    HealthComponent.PROFITABILITY: ("net_margin_pct", "percent"),
    HealthComponent.SALES_TREND: ("revenue_change_pct", "percent"),
    HealthComponent.CUSTOMER_RATING: ("average_rating", "rating"),
}

DEFAULT_HEALTH_SCORE = {
    "components": {
        "sales": {"weight": 20, "bad": 30, "good": 80},
        "expenses": {"weight": 20, "bad": 25, "good": 0},
        "profitability": {"weight": 25, "bad": 0, "good": 20},
        "sales_trend": {"weight": 20, "bad": -20, "good": 20},
        "customer_rating": {"weight": 15, "bad": "3.0", "good": "4.7"},
    },
    # {категория: {компонент: {weight/bad/good}}}
    "category_overrides": {},
    "status_thresholds": {"good": 70, "needs_improvement": 40},
    "min_reviews": 3,
    "min_completeness_pct": 40,
}

# Положителен / отрицателен фактор (точки на компонента).
POSITIVE_FROM = Decimal("70")
NEGATIVE_BELOW = Decimal("40")


# --- Конфигурация ---


def _decimal(value, where: str) -> Decimal:
    if isinstance(value, bool):
        raise ImproperlyConfigured(f"HEALTH_SCORE: {where} must be a number.")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ImproperlyConfigured(f"HEALTH_SCORE: {where} must be a number.")
    if not result.is_finite():
        raise ImproperlyConfigured(f"HEALTH_SCORE: {where} must be a finite number.")
    return result


def _merge_components(base: dict, override: dict, where: str) -> None:
    if not isinstance(override, dict):
        raise ImproperlyConfigured(f"HEALTH_SCORE: {where} must be a dict.")
    for name, values in override.items():
        if name not in HealthComponent.values:
            raise ImproperlyConfigured(f"HEALTH_SCORE: unknown component {name!r} in {where}.")
        if not isinstance(values, dict):
            raise ImproperlyConfigured(f"HEALTH_SCORE: {where}.{name} must be a dict.")
        unknown = set(values) - {"weight", "bad", "good"}
        if unknown:
            raise ImproperlyConfigured(f"HEALTH_SCORE: unknown keys {sorted(unknown)} in {where}.{name}.")
        base[name].update(values)


def _clean_components(values: dict, where: str) -> dict:
    """Проверка на теглата и праговете и превръщане в Decimal."""
    components = {}
    for name, item in values.items():
        weight = _decimal(item["weight"], f"{where}.{name}.weight")
        bad = _decimal(item["bad"], f"{where}.{name}.bad")
        good = _decimal(item["good"], f"{where}.{name}.good")
        if weight < 0:
            raise ImproperlyConfigured(f"HEALTH_SCORE: {where}.{name}.weight must not be negative.")
        if bad == good:
            raise ImproperlyConfigured(f"HEALTH_SCORE: {where}.{name}.bad and good must differ.")
        components[name] = {"weight": weight, "bad": bad, "good": good}
    if sum(item["weight"] for item in components.values()) <= 0:
        raise ImproperlyConfigured(f"HEALTH_SCORE: {where}: at least one component must have a positive weight.")
    return components


def build_config(raw: dict | None = None, category: str | None = None) -> dict:
    """
    Стойностите по подразбиране + settings.HEALTH_SCORE (+ category_overrides
    за категорията на бизнеса), проверени и превърнати в Decimal.
    """
    raw = getattr(settings, "HEALTH_SCORE", {}) if raw is None else raw
    if not isinstance(raw, dict):
        raise ImproperlyConfigured("HEALTH_SCORE must be a dict.")
    unknown = set(raw) - set(DEFAULT_HEALTH_SCORE)
    if unknown:
        raise ImproperlyConfigured(f"HEALTH_SCORE: unknown keys {sorted(unknown)}.")

    merged = copy.deepcopy(DEFAULT_HEALTH_SCORE)
    _merge_components(merged["components"], raw.get("components", {}), "components")
    merged["status_thresholds"].update(raw.get("status_thresholds", {}))
    for key in ("min_reviews", "min_completeness_pct"):
        if key in raw:
            merged[key] = raw[key]

    overrides = raw.get("category_overrides", {})
    if not isinstance(overrides, dict):
        raise ImproperlyConfigured("HEALTH_SCORE: category_overrides must be a dict.")
    components = _clean_components(merged["components"], "components")
    # Всички категории се проверяват винаги, не само тази на текущия бизнес.
    for name, override in overrides.items():
        variant = copy.deepcopy(merged["components"])
        _merge_components(variant, override, f"category_overrides.{name}")
        cleaned = _clean_components(variant, f"category_overrides.{name}")
        if name == category:
            components = cleaned

    good_from = _decimal(merged["status_thresholds"].get("good"), "status_thresholds.good")
    improve_from = _decimal(
        merged["status_thresholds"].get("needs_improvement"), "status_thresholds.needs_improvement"
    )
    if not ZERO <= improve_from <= good_from <= HUNDRED:
        raise ImproperlyConfigured(
            "HEALTH_SCORE: status_thresholds must satisfy 0 ≤ needs_improvement ≤ good ≤ 100."
        )

    min_reviews = merged["min_reviews"]
    if isinstance(min_reviews, bool) or not isinstance(min_reviews, int) or min_reviews < 1:
        raise ImproperlyConfigured("HEALTH_SCORE: min_reviews must be a positive integer.")
    min_completeness = _decimal(merged["min_completeness_pct"], "min_completeness_pct")
    if not ZERO <= min_completeness <= HUNDRED:
        raise ImproperlyConfigured("HEALTH_SCORE: min_completeness_pct must be between 0 and 100.")

    return {
        "components": components,
        "status_thresholds": {"good": good_from, "needs_improvement": improve_from},
        "min_reviews": min_reviews,
        "min_completeness_pct": min_completeness,
    }


# --- Изчисления ---


def round_score(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value).quantize(SCORE_STEP, rounding=ROUND_HALF_UP)


def linear_score(value, bad: Decimal, good: Decimal) -> Decimal | None:
    """0 точки при bad, 100 при good, линейно между тях, ограничено до [0; 100]."""
    if value is None:
        return None
    raw = (Decimal(value) - bad) * HUNDRED / (good - bad)
    return min(max(raw, ZERO), HUNDRED)


def status_for(overall, thresholds: dict) -> str:
    if overall is None:
        return HealthStatus.INSUFFICIENT_DATA
    if overall >= thresholds["good"]:
        return HealthStatus.GOOD
    if overall >= thresholds["needs_improvement"]:
        return HealthStatus.NEEDS_IMPROVEMENT
    return HealthStatus.HIGH_RISK


def count_working_days(period: Period, working_days) -> int:
    """Брой работни дни в [date_from; date_to] без цикъл по всеки ден."""
    full_weeks, rest = divmod(period.days, 7)
    count = full_weeks * len(working_days)
    start = period.date_from.weekday()
    count += sum(1 for offset in range(rest) if (start + offset) % 7 in working_days)
    return count


def sales_regularity(business, period: Period) -> tuple:
    """
    % от работните дни с поне една продажба. Броят се дните от първата продажба
    на бизнеса (по-рано няма данни) до днес (бъдещите дни не са пропуснати).
    Продажби в почивен ден не увеличават резултата.

    Връща (стойност, причина за изключване, подробности).
    """
    first = Sale.objects.filter(business=business).aggregate(first=Min("sold_at"))["first"]
    if first is None or timezone.localdate(first) > period.date_to:
        return None, "no_sales_history", {}
    start = max(period.date_from, timezone.localdate(first))
    end = min(period.date_to, timezone.localdate())
    if start > end:
        return None, "no_working_days_in_period", {}
    window = Period(start, end)
    working_days = set(business.working_days)
    total = count_working_days(window, working_days)
    if total == 0:
        return None, "no_working_days_in_period", {}
    active = sum(1 for day in daily_sales(business, window) if day.weekday() in working_days)
    details = {
        "evaluated_from": window.date_from,
        "evaluated_to": window.date_to,
        "working_days": sorted(working_days),
        "working_days_in_period": total,
        "active_working_days": active,
    }
    return Decimal(active) * HUNDRED / Decimal(total), None, details


def expense_control(current: dict, previous: dict) -> tuple:
    """
    Ръст на разходите минус ръст на приходите, в процентни пунктове.
    Нужни са приходи и разходи и в двата периода, а в предходния — различни от 0.
    """
    if current["revenue"] is None:
        return None, "no_sales_in_period", {}
    if current["expenses_total"] is None:
        return None, "no_expenses_in_period", {}
    if not previous["revenue"] or not previous["expenses_total"]:
        return None, "no_previous_period_data", {}
    expenses_change = compare(current["expenses_total"], previous["expenses_total"])["change_pct"]
    revenue_change = compare(current["revenue"], previous["revenue"])["change_pct"]
    details = {"expenses_change_pct": expenses_change, "revenue_change_pct": revenue_change}
    return expenses_change - revenue_change, None, details


def profitability(current: dict) -> tuple:
    if current["revenue"] is None:
        return None, "no_sales_in_period", {}
    if current["expenses_total"] is None:
        return None, "no_expenses_in_period", {}
    if current["revenue"] == 0:
        return None, "zero_revenue", {}
    details = {
        "revenue": current["revenue"],
        "expenses_total": current["expenses_total"],
        "net_profit": current["net_profit"],
    }
    return current["net_margin_pct"], None, details


def sales_trend(current: dict, previous: dict) -> tuple:
    """
    Промяна на приходите спрямо предходния период. Липса на продажби сега при
    продажби преди е −100 % (реален спад), а не липсващи данни.
    """
    if not previous["revenue"]:
        return None, "no_previous_period_sales", {}
    revenue = current["revenue"] if current["revenue"] is not None else Decimal("0.00")
    details = {"revenue": revenue, "previous_revenue": previous["revenue"]}
    return compare(revenue, previous["revenue"])["change_pct"], None, details


def customer_rating(business, period: Period, min_reviews: int) -> tuple:
    row = Review.objects.filter(
        business=business, review_date__gte=period.date_from, review_date__lte=period.date_to
    ).aggregate(average=Avg("rating"), count=Count("id"))
    details = {"reviews_count": row["count"], "min_reviews": min_reviews}
    if row["count"] < min_reviews:
        return None, "not_enough_reviews", details
    average = Decimal(row["average"]).quantize(RATING_STEP, rounding=ROUND_HALF_UP)
    return average, None, details


def health_score(business, period: Period, config: dict | None = None) -> dict:
    config = config or build_config(category=business.category)
    previous_period = period.previous()
    current = period_metrics(business, period)
    previous = period_metrics(business, previous_period)

    raw = {
        HealthComponent.SALES: sales_regularity(business, period),
        HealthComponent.EXPENSES: expense_control(current, previous),
        HealthComponent.PROFITABILITY: profitability(current),
        HealthComponent.SALES_TREND: sales_trend(current, previous),
        HealthComponent.CUSTOMER_RATING: customer_rating(business, period, config["min_reviews"]),
    }

    total_weight = sum(item["weight"] for item in config["components"].values())
    available_weight = sum(
        config["components"][name]["weight"] for name, (value, _r, _d) in raw.items() if value is not None
    )

    components = []
    overall_raw = ZERO
    for name, (value, reason, details) in raw.items():
        settings_ = config["components"][name]
        score = linear_score(value, settings_["bad"], settings_["good"])
        effective = contribution = None
        if score is not None and available_weight > 0:
            share = settings_["weight"] / available_weight
            effective = share * HUNDRED
            contribution = score * share
            overall_raw += contribution
        metric, unit = METRICS[name]
        components.append(
            {
                "component": name.value,
                "label": str(name.label),
                "metric": metric,
                "unit": unit,
                "value": round_score(value) if unit != "rating" else value,
                "score": round_score(score),
                # Първоначално тегло (от настройките), неговият дял от всички тегла
                # и реалният дял след преразпределението.
                "weight": settings_["weight"],
                "weight_pct": round_score(settings_["weight"] * HUNDRED / total_weight),
                "effective_weight_pct": round_score(effective),
                "contribution": round_score(contribution),
                "thresholds": {"bad": settings_["bad"], "good": settings_["good"]},
                "available": score is not None,
                "excluded_reason": reason,
                "details": details,
            }
        )

    completeness = available_weight * HUNDRED / total_weight
    enough = available_weight > 0 and completeness >= config["min_completeness_pct"]
    overall = round_score(overall_raw) if enough else None
    status = status_for(overall, config["status_thresholds"])

    return {
        "currency": business.currency,
        "period": period.as_dict(),
        "previous_period": previous_period.as_dict(),
        "overall_score": overall,
        "status": status.value,
        "status_label": str(status.label),
        "components": components,
        "factors": factors(components),
        "data_completeness": {
            "completeness_pct": round_score(completeness),
            "min_completeness_pct": config["min_completeness_pct"],
            "available_components": [item["component"] for item in components if item["available"]],
            "missing_components": [
                {"component": item["component"], "reason": item["excluded_reason"]}
                for item in components
                if not item["available"]
            ],
        },
        "status_thresholds": config["status_thresholds"],
    }


def factors(components: list) -> list:
    """
    Компонентите, които най-силно дърпат резултата нагоре или надолу.
    impact = (score − 50) × effective_weight_pct / 100 — точки над/под средата;
    подредени по сила на влиянието. Неутралните (40–70 точки) не се показват.
    """
    result = []
    for item in components:
        if not item["available"] or not item["effective_weight_pct"]:
            continue
        score = item["score"]
        if score >= POSITIVE_FROM:
            direction = "positive"
        elif score < NEGATIVE_BELOW:
            direction = "negative"
        else:
            continue
        impact = round_score((score - 50) * item["effective_weight_pct"] / HUNDRED)
        result.append(
            {
                "component": item["component"],
                "code": f"{item['component']}_{direction}",
                "direction": direction,
                "metric": item["metric"],
                "value": item["value"],
                "score": score,
                "impact": impact,
            }
        )
    result.sort(key=lambda factor: abs(factor["impact"]), reverse=True)
    return result
