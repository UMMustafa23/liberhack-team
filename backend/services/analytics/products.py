"""
Топ продукти за период: приходи, количество, дял от приходите, брутна печалба.

gross_profit е None за продукти без себестойност (unit_cost) — не 0.
При подреждане по gross_profit тези продукти са накрая.
"""
from django.db.models import Count, F, Sum
from django.db import models
from django.utils.translation import gettext_lazy as _

from services.analytics.metrics import LINE_COST, sales_in_period
from services.analytics.numbers import money, percent, units
from services.analytics.periods import Period

DEFAULT_TOP_LIMIT = 10
MAX_TOP_LIMIT = 50


class ProductOrdering(models.TextChoices):
    REVENUE = "revenue", _("Revenue")
    UNITS = "units", _("Units sold")
    GROSS_PROFIT = "gross_profit", _("Gross profit")


ORDER_FIELDS = {
    ProductOrdering.REVENUE: F("revenue").desc(),
    ProductOrdering.UNITS: F("units_sold").desc(),
    ProductOrdering.GROSS_PROFIT: F("gross_profit").desc(nulls_last=True),
}


def top_products(business, period: Period, *, limit=DEFAULT_TOP_LIMIT, order_by=ProductOrdering.REVENUE) -> dict:
    sales = sales_in_period(business, period)
    total_revenue = money(sales.aggregate(total=Sum("total_amount"))["total"])

    rows = (
        sales.values("product_id", "product__name", "product__unit_cost", "product__is_active")
        .annotate(
            revenue=Sum("total_amount"),
            units_sold=Sum("quantity"),
            sales_count=Count("id"),
            # Сума с NULL unit_cost дава NULL — точно „няма данни“.
            gross_profit=Sum("total_amount") - Sum(LINE_COST),
        )
        .order_by(ORDER_FIELDS[order_by], "product__name", "product_id")
    )
    products_sold = rows.count()

    items = []
    for row in rows[:limit]:
        revenue = money(row["revenue"])
        gross_profit = money(row["gross_profit"])
        items.append(
            {
                "product_id": row["product_id"],
                "name": row["product__name"],
                "is_active": row["product__is_active"],
                "has_cost": row["product__unit_cost"] is not None,
                "revenue": revenue,
                "revenue_share_pct": percent(revenue, total_revenue),
                "units_sold": units(row["units_sold"]),
                "sales_count": row["sales_count"],
                "gross_profit": gross_profit,
                "gross_margin_pct": percent(gross_profit, revenue),
            }
        )

    return {
        "currency": business.currency,
        "period": period.as_dict(),
        "order_by": order_by,
        "total_revenue": total_revenue,
        "products_sold": products_sold,
        "results": items,
    }
