"""
Ценови асистент: единична икономика на продуктите, цена за целеви марж
и симулатор на промяна на цената.

Само изчисления (Decimal, без float и без LLM) — нищо не се записва в Product
или в други бизнес данни, независимо от ролята.

Формули (price = Product.selling_price, cost = Product.unit_cost):
- unit_profit       = price − cost
- gross_margin_pct  = (price − cost) / price × 100   (None при price = 0)
- markup_pct        = (price − cost) / cost × 100    (None при cost = 0)
- target_price      = cost / (1 − target_margin_pct / 100), 0 ≤ target_margin_pct < 100,
                      закръглена НАГОРЕ до стотинка, за да не падне маржът под целта
- target_margin_actual_pct — реалният марж при вече закръглената target_price
                      (до 0,01, отрязан — никога не е показан по-висок от истинския)

Продукт без unit_cost не се изчислява: полетата са None, status = no_cost.

Симулаторът оценява влиянието за периода при СЪЩИЯ обем продажби (units_sold
на продукта в периода) и по ценовата листа (selling_price срещу новата цена),
за да са двата сценария сравними. Еластичността на търсенето НЕ се отчита —
това се връща изрично в assumptions/warnings.
"""
from decimal import ROUND_CEILING, Decimal

from django.db import models
from django.db.models import Count, Sum
from django.utils.translation import gettext_lazy as _

from services.analytics.metrics import sales_in_period
from services.analytics.numbers import (
    HUNDRED,
    UNITS,
    money,
    money_up,
    percent,
    percent_floor,
    subtract,
    units,
)
from services.analytics.periods import Period

DEFAULT_TARGET_MARGIN_PCT = Decimal("30.00")
# Горна граница (изключително): при 100 % формулата дели на нула.
MAX_TARGET_MARGIN_PCT = Decimal("100")


class PricingStatus(models.TextChoices):
    NO_COST = "no_cost", _("Unit cost is unknown")
    ZERO_PRICE = "zero_price", _("Selling price is zero")
    BELOW_COST = "below_cost", _("Price is below unit cost")
    BELOW_TARGET = "below_target", _("Margin is below the target")
    ON_TARGET = "on_target", _("Margin meets the target")


class PricingOrdering(models.TextChoices):
    # Най-нисък марж първо (проблемните продукти отгоре), без себестойност — накрая.
    MARGIN = "margin", _("Gross margin")
    NAME = "name", _("Name")
    UNITS = "units", _("Units sold")


def _check_target(target_margin_pct: Decimal) -> None:
    if not (0 <= target_margin_pct < MAX_TARGET_MARGIN_PCT):
        raise ValueError("target_margin_pct must be in [0; 100)")


def target_price(cost: Decimal | None, target_margin_pct: Decimal) -> Decimal | None:
    """cost / (1 − m), закръглено нагоре до стотинка. None, ако себестойността не е известна."""
    _check_target(target_margin_pct)
    if cost is None:
        return None
    return money_up(Decimal(cost) * HUNDRED / (HUNDRED - target_margin_pct))


def unit_economics(price: Decimal, cost: Decimal | None) -> dict:
    """Печалба, марж и надценка на единица при дадени цена и себестойност."""
    profit = subtract(price, cost)
    return {
        "price": money(price),
        "unit_cost": money(cost),
        "unit_profit": money(profit),
        "gross_margin_pct": percent(profit, price),
        "markup_pct": percent(profit, cost),
    }


def target_pricing(price: Decimal, cost: Decimal | None, target_margin_pct: Decimal) -> dict:
    """Цена за целевия марж, печалбата и реалният марж при нея, нужната промяна на цената."""
    target = target_price(cost, target_margin_pct)
    target_profit = subtract(target, cost)
    change = subtract(target, price)
    return {
        "target_margin_pct": target_margin_pct,
        "target_price": target,
        "target_unit_profit": money(target_profit),
        "target_margin_actual_pct": percent_floor(target_profit, target),
        "price_change_to_target": money(change),
        "price_change_to_target_pct": percent(change, price),
    }


def pricing_status(price: Decimal, cost: Decimal | None, target: Decimal | None) -> str:
    if cost is None:
        return PricingStatus.NO_COST
    if price == 0:
        return PricingStatus.ZERO_PRICE
    if price < cost:
        return PricingStatus.BELOW_COST
    if price < target:
        return PricingStatus.BELOW_TARGET
    return PricingStatus.ON_TARGET


def _sales_by_product(business, period: Period, product_ids=None) -> dict:
    sales = sales_in_period(business, period)
    if product_ids is not None:
        sales = sales.filter(product_id__in=product_ids)
    rows = sales.values("product_id").annotate(
        units_sold=Sum("quantity"), revenue=Sum("total_amount"), sales_count=Count("id")
    )
    return {row["product_id"]: row for row in rows}


def _history(row: dict | None, cost: Decimal | None) -> dict:
    """Фактическите продажби на продукта в периода (по реалните цени на продажбите)."""
    if row is None:
        return {"units_sold": None, "sales_count": 0, "revenue": None, "average_sale_price": None, "gross_profit": None}
    qty, revenue = row["units_sold"], row["revenue"]
    return {
        "units_sold": units(qty),
        "sales_count": row["sales_count"],
        "revenue": money(revenue),
        "average_sale_price": money(revenue / qty),
        "gross_profit": money(revenue - qty * cost) if cost is not None else None,
    }


def _sort_key(order_by: str):
    if order_by == PricingOrdering.NAME:
        return lambda item: (item["name"].lower(), item["product_id"])
    if order_by == PricingOrdering.UNITS:
        return lambda item: (-(item["history"]["units_sold"] or 0), item["name"].lower(), item["product_id"])
    # margin: None (без себестойност или цена 0) — накрая.
    return lambda item: (
        item["gross_margin_pct"] is None,
        item["gross_margin_pct"] or 0,
        item["name"].lower(),
        item["product_id"],
    )


def pricing_overview(
    business,
    period: Period,
    *,
    target_margin_pct: Decimal = DEFAULT_TARGET_MARGIN_PCT,
    include_inactive: bool = False,
    order_by: str = PricingOrdering.MARGIN,
) -> dict:
    """Единична икономика и цена за целевия марж за всички (активни) продукти на бизнеса."""
    _check_target(target_margin_pct)
    products = business.products.all()
    if not include_inactive:
        products = products.filter(is_active=True)
    products = list(products.only("id", "name", "category", "is_active", "selling_price", "unit_cost"))
    sales = _sales_by_product(business, period, [p.pk for p in products])

    items = []
    for product in products:
        price, cost = product.selling_price, product.unit_cost
        target = target_pricing(price, cost, target_margin_pct)
        items.append(
            {
                "product_id": product.pk,
                "name": product.name,
                "category": product.category,
                "is_active": product.is_active,
                "has_cost": cost is not None,
                **unit_economics(price, cost),
                **target,
                "status": pricing_status(price, cost, target["target_price"]),
                "history": _history(sales.get(product.pk), cost),
            }
        )
    items.sort(key=_sort_key(order_by))

    by_status = {status.value: 0 for status in PricingStatus}
    for item in items:
        by_status[item["status"]] += 1

    warnings = ["list_prices_and_current_costs"]
    if by_status[PricingStatus.NO_COST]:
        warnings.append("products_without_cost")
    if not sales:
        warnings.append("no_sales_in_period")

    return {
        "currency": business.currency,
        "period": period.as_dict(),
        "target_margin_pct": target_margin_pct,
        "order_by": order_by,
        "summary": {"products_total": len(items), "by_status": by_status},
        "results": items,
        "warnings": warnings,
    }


def _impact(qty: Decimal | None, price: Decimal, new_price: Decimal, cost: Decimal | None) -> dict | None:
    """Влияние за периода при същия обем продажби (без еластичност на търсенето)."""
    if qty is None:
        return None
    current_profit = qty * (price - cost) if cost is not None else None
    new_unit_profit = subtract(new_price, cost)

    # Колко бройки са нужни при новата цена, за да остане същата брутна печалба.
    break_even = None
    if current_profit is not None and current_profit > 0 and new_unit_profit > 0:
        break_even = (current_profit / new_unit_profit).quantize(UNITS, rounding=ROUND_CEILING)

    simulated_profit = qty * new_unit_profit if cost is not None else None
    return {
        "units_sold": units(qty),
        "revenue_current": money(qty * price),
        "revenue_simulated": money(qty * new_price),
        "revenue_change": money(qty * (new_price - price)),
        "gross_profit_current": money(current_profit),
        "gross_profit_simulated": money(simulated_profit),
        "gross_profit_change": money(subtract(simulated_profit, current_profit)),
        "gross_profit_change_pct": percent(subtract(simulated_profit, current_profit), abs(current_profit))
        if current_profit
        else None,
        "break_even_units": break_even,
        "break_even_volume_change_pct": percent(break_even - qty, qty) if break_even is not None else None,
    }


def simulate_price(
    business,
    product,
    new_price: Decimal,
    period: Period,
    *,
    target_margin_pct: Decimal = DEFAULT_TARGET_MARGIN_PCT,
    unit_cost: Decimal | None = None,
) -> dict:
    """
    Какво става с маржа и печалбата, ако продуктът се продава на new_price.

    unit_cost (по желание) замества себестойността само за изчислението —
    например за „ами ако“ или за продукт без въведена себестойност.
    """
    _check_target(target_margin_pct)
    price = product.selling_price
    cost = unit_cost if unit_cost is not None else product.unit_cost
    if unit_cost is not None:
        cost_source = "override"
    elif cost is not None:
        cost_source = "product"
    else:
        cost_source = None

    current = unit_economics(price, cost)
    simulated = unit_economics(new_price, cost)
    target = target_pricing(price, cost, target_margin_pct)
    simulated["status"] = pricing_status(new_price, cost, target["target_price"])

    row = _sales_by_product(business, period, [product.pk]).get(product.pk)
    impact = _impact(row["units_sold"] if row else None, price, new_price, cost)

    warnings = ["demand_elasticity_not_considered"]
    if cost is None:
        warnings.append("no_cost_data")
    elif new_price < cost:
        warnings.append("price_below_cost")
    if impact is None:
        warnings.append("no_sales_in_period")

    return {
        "currency": business.currency,
        "period": period.as_dict(),
        "product": {"product_id": product.pk, "name": product.name, "is_active": product.is_active},
        "cost_source": cost_source,
        "current": current,
        "simulated": simulated,
        "target": target,
        "change": {
            "price_change": money(new_price - price),
            "price_change_pct": percent(new_price - price, price),
            "unit_profit_change": money(subtract(simulated["unit_profit"], current["unit_profit"])),
            # В процентни пунктове.
            "gross_margin_change": subtract(simulated["gross_margin_pct"], current["gross_margin_pct"]),
        },
        "impact": impact,
        "assumptions": ["constant_volume", "list_prices"],
        "warnings": warnings,
    }
