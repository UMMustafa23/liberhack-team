"""Изчисляване на показателите (services/analytics): формули, Decimal, Europe/Sofia, „няма данни“ ≠ 0."""
from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase, TestCase

from apps.businesses.models import Business
from services.analytics.metrics import expenses_summary, overview, period_metrics, sales_summary
from services.analytics.numbers import compare, money, percent
from services.analytics.periods import Granularity, Period, default_period, iter_buckets
from services.analytics.products import ProductOrdering, top_products
from services.analytics.timeseries import sales_timeseries
from tests.data_helpers import SOFIA, make_expense, make_product, make_sale, sofia

MARCH = Period(date(2026, 3, 1), date(2026, 3, 31))


class PeriodTests(SimpleTestCase):
    def test_days_and_previous_period(self):
        self.assertEqual(MARCH.days, 31)
        previous = MARCH.previous()
        self.assertEqual((previous.date_from, previous.date_to), (date(2026, 1, 29), date(2026, 2, 28)))
        self.assertEqual(previous.days, 31)

    def test_bounds_are_local_midnight(self):
        self.assertEqual(MARCH.start, sofia(2026, 3, 1, 0, 0))
        self.assertEqual(MARCH.end, sofia(2026, 4, 1, 0, 0))
        self.assertEqual(MARCH.start.utcoffset().total_seconds(), 2 * 3600)
        # 29.03.2026 — преминаване към лятно часово време.
        self.assertEqual(MARCH.end.astimezone(SOFIA).utcoffset().total_seconds(), 3 * 3600)

    def test_invalid_period(self):
        with self.assertRaises(ValueError):
            Period(date(2026, 3, 2), date(2026, 3, 1))

    def test_default_period_is_last_30_days(self):
        period = default_period(today=date(2026, 3, 31))
        self.assertEqual((period.date_from, period.date_to), (date(2026, 3, 2), date(2026, 3, 31)))

    def test_week_buckets_start_on_monday_and_are_clipped(self):
        buckets = list(iter_buckets(MARCH, Granularity.WEEK))
        # 01.03.2026 е неделя: седмицата започва в понеделник 23.02, но се отрязва до 01.03.
        self.assertEqual(buckets[0], (date(2026, 2, 23), date(2026, 3, 1), date(2026, 3, 1)))
        self.assertEqual(buckets[1], (date(2026, 3, 2), date(2026, 3, 2), date(2026, 3, 8)))
        self.assertEqual(buckets[-1], (date(2026, 3, 30), date(2026, 3, 30), date(2026, 3, 31)))
        self.assertEqual(len(buckets), 6)

    def test_month_buckets_across_year(self):
        period = Period(date(2025, 12, 15), date(2026, 2, 10))
        self.assertEqual(
            list(iter_buckets(period, Granularity.MONTH)),
            [
                (date(2025, 12, 1), date(2025, 12, 15), date(2025, 12, 31)),
                (date(2026, 1, 1), date(2026, 1, 1), date(2026, 1, 31)),
                (date(2026, 2, 1), date(2026, 2, 1), date(2026, 2, 10)),
            ],
        )

    def test_day_buckets(self):
        self.assertEqual(len(list(iter_buckets(MARCH, Granularity.DAY))), 31)


class NumbersTests(SimpleTestCase):
    def test_money_rounds_half_up(self):
        self.assertEqual(money(Decimal("2.345")), Decimal("2.35"))
        self.assertIsNone(money(None))

    def test_percent(self):
        self.assertEqual(percent(Decimal("1"), Decimal("3")), Decimal("33.3"))
        self.assertIsNone(percent(Decimal("1"), Decimal("0")))
        self.assertIsNone(percent(None, Decimal("3")))

    def test_compare(self):
        self.assertEqual(
            compare(Decimal("150.00"), Decimal("100.00")),
            {"value": Decimal("150.00"), "previous": Decimal("100.00"), "change": Decimal("50.00"),
             "change_pct": Decimal("50.0")},
        )
        # Спад при отрицателна предходна стойност: процентът е спрямо модула.
        self.assertEqual(compare(Decimal("-50"), Decimal("-100"))["change_pct"], Decimal("50.0"))

    def test_compare_without_base(self):
        self.assertIsNone(compare(Decimal("10"), Decimal("0"))["change_pct"])
        self.assertEqual(compare(Decimal("10"), Decimal("0"))["change"], Decimal("10"))
        self.assertEqual(compare(Decimal("10"), None)["change"], None)
        self.assertIsNone(compare(None, Decimal("10"))["change_pct"])

    def test_compare_percent_metric_has_no_relative_change(self):
        result = compare(Decimal("40.0"), Decimal("20.0"), is_percent=True)
        self.assertEqual(result["change"], Decimal("20.0"))
        self.assertIsNone(result["change_pct"])


class MetricsTestCase(TestCase):
    def setUp(self):
        self.business = Business.objects.create(name="Пекарна Слънце", currency="EUR")
        self.other = Business.objects.create(name="Кафе Ъгъла")
        self.bread = make_product(self.business, name="Хляб", price="2.50", cost="1.00")
        self.cake = make_product(self.business, name="Торта", price="20.00", cost="8.00")
        self.coffee = make_product(self.business, name="Кафе", price="1.50", cost=None)


class SalesSummaryTests(MetricsTestCase):
    def test_revenue_count_units_average(self):
        make_sale(self.bread, quantity="4", sold_at=sofia(2026, 3, 2, 9, 0))  # 10.00
        make_sale(self.cake, quantity="1", sold_at=sofia(2026, 3, 3, 9, 0))  # 20.00
        make_sale(self.coffee, quantity="0.5", unit_price="2.00", sold_at=sofia(2026, 3, 4, 9, 0))  # 1.00
        summary = sales_summary(self.business, MARCH)
        self.assertEqual(summary["revenue"], Decimal("31.00"))
        self.assertEqual(summary["sales_count"], 3)
        self.assertEqual(summary["units_sold"], Decimal("5.500"))
        self.assertEqual(summary["average_sale_value"], Decimal("10.33"))

    def test_cogs_and_gross_profit_only_for_products_with_cost(self):
        make_sale(self.bread, quantity="4")  # 10.00, cost 4.00
        make_sale(self.cake, quantity="1")  # 20.00, cost 8.00
        make_sale(self.coffee, quantity="10")  # 15.00, без себестойност
        summary = sales_summary(self.business, MARCH)
        self.assertEqual(summary["revenue"], Decimal("45.00"))
        self.assertEqual(summary["revenue_with_cost"], Decimal("30.00"))
        self.assertEqual(summary["cogs"], Decimal("12.00"))
        self.assertEqual(summary["gross_profit"], Decimal("18.00"))
        self.assertEqual(summary["gross_margin_pct"], Decimal("60.0"))
        self.assertEqual(summary["cost_coverage_pct"], Decimal("66.7"))

    def test_fractional_quantity_cost_is_rounded_to_cent(self):
        product = make_product(self.business, name="Сирене", price="12.00", cost="7.33")
        make_sale(product, quantity="0.333")  # 3.996 → 4.00; cogs 2.44089 → 2.44
        summary = sales_summary(self.business, MARCH)
        self.assertEqual(summary["revenue"], Decimal("4.00"))
        self.assertEqual(summary["cogs"], Decimal("2.44"))
        self.assertEqual(summary["gross_profit"], Decimal("1.56"))

    def test_no_cost_at_all_gives_none_not_zero(self):
        make_sale(self.coffee, quantity="2")
        summary = sales_summary(self.business, MARCH)
        self.assertEqual(summary["revenue"], Decimal("3.00"))
        self.assertIsNone(summary["cogs"])
        self.assertIsNone(summary["gross_profit"])
        self.assertIsNone(summary["gross_margin_pct"])
        self.assertEqual(summary["cost_coverage_pct"], Decimal("0.0"))

    def test_empty_period_is_none_not_zero(self):
        summary = sales_summary(self.business, MARCH)
        self.assertIsNone(summary["revenue"])
        self.assertEqual(summary["sales_count"], 0)
        self.assertIsNone(summary["units_sold"])
        self.assertIsNone(summary["average_sale_value"])
        self.assertIsNone(summary["gross_profit"])
        self.assertIsNone(summary["cost_coverage_pct"])

    def test_free_sales_are_zero_not_none(self):
        make_sale(self.bread, quantity="1", unit_price="0")
        summary = sales_summary(self.business, MARCH)
        self.assertEqual(summary["revenue"], Decimal("0.00"))
        self.assertEqual(summary["cost_coverage_pct"], Decimal("100.0"))
        self.assertEqual(summary["gross_profit"], Decimal("-1.00"))
        self.assertIsNone(summary["gross_margin_pct"])

    def test_period_bounds_use_sofia_time(self):
        make_sale(self.bread, quantity="1", sold_at=sofia(2026, 2, 28, 23, 59))  # извън
        make_sale(self.bread, quantity="2", sold_at=sofia(2026, 3, 1, 0, 0))  # вътре
        make_sale(self.bread, quantity="3", sold_at=sofia(2026, 3, 31, 23, 30))  # вътре (в UTC е 20:30)
        make_sale(self.bread, quantity="4", sold_at=sofia(2026, 4, 1, 0, 30))  # извън (в UTC е 31.03)
        self.assertEqual(sales_summary(self.business, MARCH)["units_sold"], Decimal("5.000"))

    def test_other_business_is_ignored(self):
        make_sale(make_product(self.other, name="Хляб"), quantity="100")
        self.assertIsNone(sales_summary(self.business, MARCH)["revenue"])


class ExpensesAndProfitTests(MetricsTestCase):
    def test_expenses_by_category(self):
        make_expense(self.business, amount="300.00", category="rent", expense_date=date(2026, 3, 1))
        make_expense(self.business, amount="50.00", category="ingredients", expense_date=date(2026, 3, 10))
        make_expense(self.business, amount="50.00", category="ingredients", expense_date=date(2026, 3, 31))
        make_expense(self.business, amount="999.00", category="rent", expense_date=date(2026, 4, 1))  # извън
        make_expense(self.other, amount="999.00", category="rent")
        result = expenses_summary(self.business, MARCH)
        self.assertEqual(result["expenses_total"], Decimal("400.00"))
        by_category = {item["category"]: item for item in result["expenses_by_category"]}
        self.assertEqual(len(by_category), 9)
        self.assertEqual(by_category["rent"]["amount"], Decimal("300.00"))
        self.assertEqual(by_category["rent"]["share_pct"], Decimal("75.0"))
        self.assertEqual(by_category["ingredients"]["amount"], Decimal("100.00"))
        self.assertEqual(by_category["salaries"]["amount"], Decimal("0.00"))
        self.assertEqual(by_category["salaries"]["share_pct"], Decimal("0.0"))

    def test_no_expenses_is_none(self):
        result = expenses_summary(self.business, MARCH)
        self.assertIsNone(result["expenses_total"])
        self.assertTrue(all(item["amount"] is None for item in result["expenses_by_category"]))

    def test_net_profit_is_revenue_minus_expenses_without_cogs(self):
        make_sale(self.cake, quantity="10")  # 200.00, cogs 80.00
        make_expense(self.business, amount="150.00", category="ingredients")
        metrics = period_metrics(self.business, MARCH)
        self.assertEqual(metrics["gross_profit"], Decimal("120.00"))
        self.assertEqual(metrics["net_profit"], Decimal("50.00"))
        self.assertEqual(metrics["net_margin_pct"], Decimal("25.0"))

    def test_loss(self):
        make_sale(self.bread, quantity="4")  # 10.00
        make_expense(self.business, amount="30.00")
        metrics = period_metrics(self.business, MARCH)
        self.assertEqual(metrics["net_profit"], Decimal("-20.00"))
        self.assertEqual(metrics["net_margin_pct"], Decimal("-200.0"))

    def test_net_profit_needs_both_sales_and_expenses(self):
        make_sale(self.bread, quantity="4")
        self.assertIsNone(period_metrics(self.business, MARCH)["net_profit"])
        self.assertIsNone(period_metrics(self.business, MARCH)["net_margin_pct"])


class OverviewTests(MetricsTestCase):
    def test_comparison_with_previous_period(self):
        make_sale(self.cake, quantity="5", sold_at=sofia(2026, 2, 15, 10, 0))  # 100.00 (предходен)
        make_sale(self.cake, quantity="6", sold_at=sofia(2026, 3, 15, 10, 0))  # 120.00
        make_expense(self.business, amount="40.00", expense_date=date(2026, 2, 15))
        make_expense(self.business, amount="60.00", expense_date=date(2026, 3, 15))
        result = overview(self.business, MARCH)
        metrics = result["metrics"]
        self.assertEqual(result["currency"], "EUR")
        self.assertEqual(result["previous_period"]["date_from"], date(2026, 1, 29))
        self.assertEqual(metrics["revenue"]["value"], Decimal("120.00"))
        self.assertEqual(metrics["revenue"]["previous"], Decimal("100.00"))
        self.assertEqual(metrics["revenue"]["change"], Decimal("20.00"))
        self.assertEqual(metrics["revenue"]["change_pct"], Decimal("20.0"))
        self.assertEqual(metrics["net_profit"]["value"], Decimal("60.00"))
        self.assertEqual(metrics["net_profit"]["previous"], Decimal("60.00"))
        self.assertEqual(metrics["net_profit"]["change_pct"], Decimal("0.0"))
        self.assertEqual(metrics["sales_count"]["change"], 0)
        self.assertEqual(metrics["gross_margin_pct"]["value"], Decimal("60.0"))
        self.assertIsNone(metrics["gross_margin_pct"]["change_pct"])

    def test_previous_period_without_data(self):
        make_sale(self.bread, quantity="1", sold_at=sofia(2026, 3, 15, 10, 0))
        result = overview(self.business, MARCH)
        self.assertIsNone(result["metrics"]["revenue"]["previous"])
        self.assertIsNone(result["metrics"]["revenue"]["change"])
        self.assertIsNone(result["metrics"]["revenue"]["change_pct"])
        self.assertIn("no_sales_in_previous_period", result["data_completeness"]["warnings"])

    def test_data_completeness(self):
        make_sale(self.bread, quantity="4", sold_at=sofia(2026, 3, 10, 10, 0))
        make_sale(self.coffee, quantity="2", sold_at=sofia(2026, 3, 20, 23, 30))
        completeness = overview(self.business, MARCH)["data_completeness"]
        self.assertTrue(completeness["has_sales"])
        self.assertFalse(completeness["has_expenses"])
        self.assertEqual(completeness["cogs_basis"], "current_unit_cost")
        self.assertEqual(completeness["products_without_cost"], 1)
        self.assertEqual(completeness["sold_products_without_cost"], 1)
        self.assertEqual(completeness["cost_coverage_pct"], Decimal("76.9"))
        self.assertEqual(completeness["first_sale_date"], date(2026, 3, 10))
        self.assertEqual(completeness["last_sale_date"], date(2026, 3, 20))
        self.assertIsNone(completeness["first_expense_date"])
        self.assertEqual(
            completeness["warnings"],
            [
                "no_expenses_in_period",
                "partial_cost_coverage",
                "products_without_cost",
                "period_starts_before_first_sale",
                "no_sales_in_previous_period",
            ],
        )

    def test_empty_business(self):
        result = overview(self.business, MARCH)
        self.assertIsNone(result["metrics"]["revenue"]["value"])
        self.assertEqual(result["metrics"]["sales_count"]["value"], 0)
        self.assertIn("no_sales_in_period", result["data_completeness"]["warnings"])
        self.assertNotIn("no_cost_data", result["data_completeness"]["warnings"])

    def test_no_cost_data_warning(self):
        make_sale(self.coffee, quantity="1")
        self.assertIn("no_cost_data", overview(self.business, MARCH)["data_completeness"]["warnings"])


class TimeseriesTests(MetricsTestCase):
    def test_daily_points_with_gaps(self):
        period = Period(date(2026, 3, 1), date(2026, 3, 3))
        make_sale(self.bread, quantity="2", sold_at=sofia(2026, 3, 1, 23, 30))  # 5.00, в UTC е 21:30
        make_sale(self.bread, quantity="2", sold_at=sofia(2026, 3, 3, 0, 15))  # 5.00, в UTC е 02.03
        make_expense(self.business, amount="3.00", expense_date=date(2026, 3, 1))
        points = sales_timeseries(self.business, period, Granularity.DAY)["points"]
        self.assertEqual([p["start"] for p in points], [date(2026, 3, 1), date(2026, 3, 2), date(2026, 3, 3)])
        first, gap, last = points
        self.assertEqual((first["revenue"], first["expenses"], first["net_profit"]),
                         (Decimal("5.00"), Decimal("3.00"), Decimal("2.00")))
        self.assertEqual((gap["revenue"], gap["sales_count"], gap["has_sales"]), (None, 0, False))
        self.assertIsNone(gap["net_profit"])
        self.assertEqual(last["revenue"], Decimal("5.00"))
        self.assertIsNone(last["expenses"])
        self.assertFalse(last["has_expenses"])

    def test_dst_day(self):
        # 29.03.2026 03:00 → 04:00: денят е 23 часа, но е един интервал.
        period = Period(date(2026, 3, 29), date(2026, 3, 30))
        make_sale(self.bread, quantity="1", sold_at=sofia(2026, 3, 29, 0, 30))
        make_sale(self.bread, quantity="1", sold_at=sofia(2026, 3, 29, 23, 30))
        points = sales_timeseries(self.business, period, Granularity.DAY)["points"]
        self.assertEqual(points[0]["sales_count"], 2)
        self.assertEqual(points[1]["sales_count"], 0)

    def test_weekly_and_monthly(self):
        make_sale(self.bread, quantity="1", sold_at=sofia(2026, 3, 1, 10, 0))  # неделя
        make_sale(self.bread, quantity="1", sold_at=sofia(2026, 3, 2, 10, 0))  # понеделник
        make_sale(self.bread, quantity="1", sold_at=sofia(2026, 3, 8, 10, 0))
        make_expense(self.business, amount="10.00", expense_date=date(2026, 3, 8))
        weekly = sales_timeseries(self.business, MARCH, Granularity.WEEK)["points"]
        self.assertEqual([p["sales_count"] for p in weekly], [1, 2, 0, 0, 0, 0])
        self.assertEqual(weekly[1]["revenue"], Decimal("5.00"))
        self.assertEqual(weekly[1]["expenses"], Decimal("10.00"))
        self.assertEqual(weekly[1]["net_profit"], Decimal("-5.00"))
        monthly = sales_timeseries(self.business, Period(date(2026, 2, 1), date(2026, 3, 31)), Granularity.MONTH)
        self.assertEqual([p["revenue"] for p in monthly["points"]], [None, Decimal("7.50")])
        self.assertEqual(monthly["points"][1]["units_sold"], Decimal("3.000"))


class TopProductsTests(MetricsTestCase):
    def setUp(self):
        super().setUp()
        make_sale(self.bread, quantity="20")  # 50.00, печалба 30.00
        make_sale(self.cake, quantity="2")  # 40.00, печалба 24.00
        make_sale(self.cake, quantity="1")  # 20.00, печалба 12.00
        make_sale(self.coffee, quantity="100")  # 150.00, без себестойност

    def test_by_revenue(self):
        result = top_products(self.business, MARCH)
        self.assertEqual(result["total_revenue"], Decimal("260.00"))
        self.assertEqual(result["products_sold"], 3)
        names = [item["name"] for item in result["results"]]
        self.assertEqual(names, ["Кафе", "Торта", "Хляб"])
        cake = result["results"][1]
        self.assertEqual(cake["revenue"], Decimal("60.00"))
        self.assertEqual(cake["sales_count"], 2)
        self.assertEqual(cake["units_sold"], Decimal("3.000"))
        self.assertEqual(cake["gross_profit"], Decimal("36.00"))
        self.assertEqual(cake["gross_margin_pct"], Decimal("60.0"))
        self.assertEqual(cake["revenue_share_pct"], Decimal("23.1"))
        coffee = result["results"][0]
        self.assertFalse(coffee["has_cost"])
        self.assertIsNone(coffee["gross_profit"])

    def test_by_gross_profit_puts_unknown_last(self):
        result = top_products(self.business, MARCH, order_by=ProductOrdering.GROSS_PROFIT)
        self.assertEqual([item["name"] for item in result["results"]], ["Торта", "Хляб", "Кафе"])

    def test_by_units_and_limit(self):
        result = top_products(self.business, MARCH, order_by=ProductOrdering.UNITS, limit=2)
        self.assertEqual([item["name"] for item in result["results"]], ["Кафе", "Хляб"])
        self.assertEqual(result["products_sold"], 3)

    def test_empty_period(self):
        result = top_products(self.business, Period(date(2025, 1, 1), date(2025, 1, 31)))
        self.assertIsNone(result["total_revenue"])
        self.assertEqual(result["results"], [])
