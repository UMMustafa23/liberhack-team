"""
Основни финансови показатели на бизнеса за период.

Само собствен Python код и агрегации в PostgreSQL (без LLM). Всички суми са
във валутата на бизнеса (Business.currency), Decimal, закръглени до стотинка.

Формули:
- revenue            = Σ Sale.total_amount
- sales_count        = брой записи Sale (това са редове продажби, не касови бележки)
- units_sold         = Σ Sale.quantity
- average_sale_value = revenue / sales_count
- expenses_total     = Σ Expense.amount
- cogs               = Σ quantity × Product.unit_cost, само за продукти с известна себестойност
- gross_profit       = revenue_with_cost − cogs (само продажбите с известна себестойност)
- gross_margin_pct   = gross_profit / revenue_with_cost × 100
- net_profit         = revenue − expenses_total
- net_margin_pct     = net_profit / revenue × 100

net_profit не изважда cogs: съставките обикновено вече са въведени като разход
(категория ingredients), а иначе биха се извадили два пъти.

Себестойността е текущата Product.unit_cost — снимка към момента на продажбата
няма, затова промяна на unit_cost преизчислява и минали периоди.

„Няма данни“ е None, а не 0: период без продажби има revenue = None,
период без разходи — expenses_total = None, а net_profit изисква и двете.
"""
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Max, Min, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.expenses.models import Expense, ExpenseCategory
from apps.products.models import Product
from apps.sales.models import Sale
from services.analytics.numbers import compare, money, percent, subtract, units
from services.analytics.periods import Period

# Основа на себестойността — показва се в отговора, за да е ясно откъде идва cogs.
COGS_BASIS = "current_unit_cost"

LINE_COST = ExpressionWrapper(
    F("quantity") * F("product__unit_cost"),
    output_field=DecimalField(max_digits=26, decimal_places=5),
)
HAS_COST = Q(product__unit_cost__isnull=False)


def sales_in_period(business, period: Period):
    return Sale.objects.filter(business=business, sold_at__gte=period.start, sold_at__lt=period.end)


def expenses_in_period(business, period: Period):
    return Expense.objects.filter(
        business=business, expense_date__gte=period.date_from, expense_date__lte=period.date_to
    )


def sales_summary(business, period: Period) -> dict:
    """Приходи, брой продажби, себестойност и брутна печалба за периода (една заявка)."""
    row = sales_in_period(business, period).aggregate(
        revenue=Sum("total_amount"),
        sales_count=Count("id"),
        units_sold=Sum("quantity"),
        revenue_with_cost=Sum("total_amount", filter=HAS_COST),
        sales_with_cost=Count("id", filter=HAS_COST),
        cogs=Sum(LINE_COST, filter=HAS_COST),
    )
    count = row["sales_count"]
    with_cost = row["sales_with_cost"]
    revenue = money(row["revenue"])
    revenue_with_cost = money(row["revenue_with_cost"]) if with_cost else None
    cogs = money(row["cogs"]) if with_cost else None
    gross_profit = subtract(revenue_with_cost, cogs)

    # Покритие със себестойност — по приходи; ако приходите са 0 (продажби на цена 0) — по брой.
    if not count:
        coverage = None
    elif revenue:
        coverage = percent(revenue_with_cost or 0, revenue)
    else:
        coverage = percent(with_cost, count)

    return {
        "revenue": revenue,
        "sales_count": count,
        "units_sold": units(row["units_sold"]),
        "average_sale_value": money(revenue / count) if count else None,
        "revenue_with_cost": revenue_with_cost,
        "sales_with_cost": with_cost,
        "cogs": cogs,
        "gross_profit": gross_profit,
        "gross_margin_pct": percent(gross_profit, revenue_with_cost),
        "cost_coverage_pct": coverage,
    }


def expenses_summary(business, period: Period) -> dict:
    """Общо разходи и разбивка по всички категории (в реда на ExpenseCategory)."""
    rows = dict(
        expenses_in_period(business, period)
        .values("category")
        .annotate(total=Sum("amount"))
        .values_list("category", "total")
    )
    total = money(sum(rows.values())) if rows else None
    by_category = []
    for category in ExpenseCategory:
        # При липса на разходи в периода сумите по категории също са None.
        amount = money(rows.get(category.value, 0)) if total is not None else None
        by_category.append(
            {
                "category": category.value,
                "label": str(category.label),
                "amount": amount,
                "share_pct": percent(amount, total),
            }
        )
    return {"expenses_total": total, "expenses_by_category": by_category}


def period_metrics(business, period: Period) -> dict:
    """Всички основни показатели за един период."""
    sales = sales_summary(business, period)
    expenses = expenses_summary(business, period)
    net_profit = subtract(sales["revenue"], expenses["expenses_total"])
    return {
        **sales,
        **expenses,
        "net_profit": net_profit,
        "net_margin_pct": percent(net_profit, sales["revenue"]),
    }


# Показатели, които се сравняват с предходния период (и дали са проценти).
COMPARED_METRICS = {
    "revenue": False,
    "sales_count": False,
    "units_sold": False,
    "average_sale_value": False,
    "expenses_total": False,
    "cogs": False,
    "gross_profit": False,
    "gross_margin_pct": True,
    "net_profit": False,
    "net_margin_pct": True,
}


def data_completeness(business, period: Period, current: dict, previous: dict) -> dict:
    """
    Доколко може да се вярва на числата: липсваща себестойност, празни периоди,
    период преди първите данни. warnings са кодове за превод във frontend.
    """
    sale_bounds = Sale.objects.filter(business=business).aggregate(first=Min("sold_at"), last=Max("sold_at"))
    expense_bounds = Expense.objects.filter(business=business).aggregate(
        first=Min("expense_date"), last=Max("expense_date")
    )
    first_sale = timezone.localdate(sale_bounds["first"]) if sale_bounds["first"] else None
    last_sale = timezone.localdate(sale_bounds["last"]) if sale_bounds["last"] else None

    products_without_cost = Product.objects.filter(business=business, unit_cost__isnull=True).count()
    sold_without_cost = (
        sales_in_period(business, period)
        .filter(product__unit_cost__isnull=True)
        .values("product_id")
        .distinct()
        .count()
    )

    has_sales = current["sales_count"] > 0
    has_expenses = current["expenses_total"] is not None
    coverage = current["cost_coverage_pct"]

    warnings = []
    if not has_sales:
        warnings.append("no_sales_in_period")
    if not has_expenses:
        warnings.append("no_expenses_in_period")
    if has_sales and current["sales_with_cost"] == 0:
        warnings.append("no_cost_data")
    elif sold_without_cost:
        warnings.append("partial_cost_coverage")
    if products_without_cost:
        warnings.append("products_without_cost")
    if first_sale and first_sale > period.date_from:
        warnings.append("period_starts_before_first_sale")
    if previous["sales_count"] == 0:
        warnings.append("no_sales_in_previous_period")

    return {
        "has_sales": has_sales,
        "has_expenses": has_expenses,
        "cost_coverage_pct": coverage,
        "cogs_basis": COGS_BASIS,
        "products_without_cost": products_without_cost,
        "sold_products_without_cost": sold_without_cost,
        "first_sale_date": first_sale,
        "last_sale_date": last_sale,
        "first_expense_date": expense_bounds["first"],
        "last_expense_date": expense_bounds["last"],
        "warnings": warnings,
    }


def overview(business, period: Period) -> dict:
    """Обобщение за периода със сравнение спрямо предходния период със същата дължина."""
    previous_period = period.previous()
    current = period_metrics(business, period)
    previous = period_metrics(business, previous_period)
    return {
        "currency": business.currency,
        "period": period.as_dict(),
        "previous_period": previous_period.as_dict(),
        "metrics": {
            name: compare(current[name], previous[name], is_percent=is_pct)
            for name, is_pct in COMPARED_METRICS.items()
        },
        "expenses_by_category": current["expenses_by_category"],
        "data_completeness": data_completeness(business, period, current, previous),
    }


def daily_sales(business, period: Period) -> dict:
    """{ден (местно време): (revenue, sales_count, units_sold)} — само дните с продажби."""
    rows = (
        sales_in_period(business, period)
        .annotate(day=TruncDate("sold_at", tzinfo=timezone.get_current_timezone()))
        .values("day")
        .annotate(revenue=Sum("total_amount"), sales_count=Count("id"), units_sold=Sum("quantity"))
        .values_list("day", "revenue", "sales_count", "units_sold")
    )
    return {day: (revenue, count, qty) for day, revenue, count, qty in rows}


def daily_expenses(business, period: Period) -> dict:
    """{ден: сума} — само дните с разходи."""
    rows = (
        expenses_in_period(business, period)
        .values("expense_date")
        .annotate(total=Sum("amount"))
        .values_list("expense_date", "total")
    )
    return dict(rows)
