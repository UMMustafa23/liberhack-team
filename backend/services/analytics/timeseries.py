"""
Динамика по интервали (ден / седмица / месец) по местно време.

PostgreSQL групира по ден (TruncDate в Europe/Sofia), а седмиците и месеците
се сглобяват от дните в Python — така границите на интервалите са еднакви
за продажбите (DateTimeField) и разходите (DateField).

Интервал без продажби има revenue = None и has_sales = False (не 0):
липсата на запис не доказва, че продажби не е имало. sales_count остава 0.
"""
from decimal import Decimal

from services.analytics.metrics import daily_expenses, daily_sales
from services.analytics.numbers import money, subtract, units
from services.analytics.periods import Period, bucket_start, iter_buckets


def sales_timeseries(business, period: Period, granularity: str) -> dict:
    sales_by_day = daily_sales(business, period)
    expenses_by_day = daily_expenses(business, period)

    totals = {}
    for key, _start, _end in iter_buckets(period, granularity):
        totals[key] = {"revenue": None, "sales_count": 0, "units_sold": None, "expenses": None}
    for day, (revenue, count, qty) in sales_by_day.items():
        bucket = totals[bucket_start(day, granularity)]
        bucket["revenue"] = (bucket["revenue"] or Decimal(0)) + revenue
        bucket["sales_count"] += count
        bucket["units_sold"] = (bucket["units_sold"] or Decimal(0)) + qty
    for day, amount in expenses_by_day.items():
        bucket = totals[bucket_start(day, granularity)]
        bucket["expenses"] = (bucket["expenses"] or Decimal(0)) + amount

    points = []
    for key, start, end in iter_buckets(period, granularity):
        bucket = totals[key]
        revenue = money(bucket["revenue"])
        expenses = money(bucket["expenses"])
        points.append(
            {
                "start": start,
                "end": end,
                "revenue": revenue,
                "sales_count": bucket["sales_count"],
                "units_sold": units(bucket["units_sold"]),
                "expenses": expenses,
                "net_profit": subtract(revenue, expenses),
                "has_sales": revenue is not None,
                "has_expenses": expenses is not None,
            }
        )

    return {
        "currency": business.currency,
        "period": period.as_dict(),
        "granularity": granularity,
        "points": points,
    }
