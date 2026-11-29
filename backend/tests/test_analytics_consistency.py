"""
Съгласуваност между показателите: overview, динамиката (ден/седмица/месец)
и топ продуктите се смятат по различен път, но трябва да дават едни и същи суми.
"""
from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.businesses.models import Business
from services.analytics.metrics import period_metrics
from services.analytics.periods import Granularity, Period
from services.analytics.products import MAX_TOP_LIMIT, top_products
from services.analytics.timeseries import sales_timeseries
from tests.data_helpers import make_expense, make_product, make_sale, sofia

# От сряда до неделя: непълни седмици в двата края, граница на месеца и смяна на часа (29.03).
PERIOD = Period(date(2026, 3, 25), date(2026, 4, 12))


def total(values):
    return sum((value for value in values if value is not None), Decimal("0"))


class AnalyticsConsistencyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.business = Business.objects.create(name="Пекарна Слънце", currency="EUR")
        bread = make_product(cls.business, name="Хляб", price="2.50", cost="1.00")
        cake = make_product(cls.business, name="Торта", price="20.00", cost="8.00")
        coffee = make_product(cls.business, name="Кафе", price="1.50", cost=None)

        make_sale(bread, quantity="4", sold_at=sofia(2026, 3, 25, 9, 0))  # 10.00
        make_sale(coffee, quantity="2", sold_at=sofia(2026, 3, 30, 10, 0))  # 3.00
        make_sale(cake, quantity="1", sold_at=sofia(2026, 3, 31, 23, 30))  # 20.00, още в март
        make_sale(coffee, quantity="3", sold_at=sofia(2026, 4, 1, 0, 10))  # 4.50
        make_sale(bread, quantity="1.5", unit_price="2.35", sold_at=sofia(2026, 4, 6, 12, 0))  # 3.525 → 3.53
        make_sale(cake, quantity="2", sold_at=sofia(2026, 4, 12, 23, 59))  # 40.00
        # Извън периода.
        make_sale(bread, quantity="10", sold_at=sofia(2026, 3, 24, 23, 59))
        make_sale(cake, quantity="5", sold_at=sofia(2026, 4, 13, 0, 0))

        make_expense(cls.business, amount="30.00", expense_date=date(2026, 3, 31))
        make_expense(cls.business, amount="12.50", expense_date=date(2026, 4, 1), category="utilities")
        make_expense(cls.business, amount="7.25", expense_date=date(2026, 4, 12), category="rent")
        make_expense(cls.business, amount="100.00", expense_date=date(2026, 3, 24))
        make_expense(cls.business, amount="100.00", expense_date=date(2026, 4, 13))

        # Данните на друг бизнес не се смесват.
        other = Business.objects.create(name="Кафе Ъгъла")
        make_sale(make_product(other, name="Хляб"), quantity="7", sold_at=sofia(2026, 4, 1, 12, 0))
        make_expense(other, amount="55.00", expense_date=date(2026, 4, 1))

    def setUp(self):
        self.metrics = period_metrics(self.business, PERIOD)

    def test_expected_totals(self):
        # Изчислено на ръка — котва за останалите проверки.
        self.assertEqual(self.metrics["revenue"], Decimal("81.03"))
        self.assertEqual(self.metrics["sales_count"], 6)
        self.assertEqual(self.metrics["units_sold"], Decimal("13.500"))
        self.assertEqual(self.metrics["expenses_total"], Decimal("49.75"))
        self.assertEqual(self.metrics["revenue_with_cost"], Decimal("73.53"))
        self.assertEqual(self.metrics["cogs"], Decimal("29.50"))  # 5.5 × 1.00 + 3 × 8.00
        self.assertEqual(self.metrics["gross_profit"], Decimal("44.03"))
        self.assertEqual(self.metrics["net_profit"], Decimal("31.28"))

    def test_timeseries_sums_match_period_totals(self):
        expected_points = {Granularity.DAY: 19, Granularity.WEEK: 3, Granularity.MONTH: 2}
        for granularity, count in expected_points.items():
            with self.subTest(granularity=granularity):
                points = sales_timeseries(self.business, PERIOD, granularity)["points"]
                self.assertEqual(len(points), count)
                self.assertEqual(points[0]["start"], PERIOD.date_from)
                self.assertEqual(points[-1]["end"], PERIOD.date_to)
                self.assertEqual(total(p["revenue"] for p in points), self.metrics["revenue"])
                self.assertEqual(total(p["expenses"] for p in points), self.metrics["expenses_total"])
                self.assertEqual(sum(p["sales_count"] for p in points), self.metrics["sales_count"])
                self.assertEqual(total(p["units_sold"] for p in points), self.metrics["units_sold"])

        months = sales_timeseries(self.business, PERIOD, Granularity.MONTH)["points"]
        self.assertEqual([m["revenue"] for m in months], [Decimal("33.00"), Decimal("48.03")])

    def test_top_products_match_period_totals(self):
        result = top_products(self.business, PERIOD, limit=MAX_TOP_LIMIT)
        items = result["results"]
        with_cost = [item for item in items if item["has_cost"]]

        self.assertEqual(result["products_sold"], 3)
        self.assertEqual(result["total_revenue"], self.metrics["revenue"])
        self.assertEqual(total(item["revenue"] for item in items), self.metrics["revenue"])
        self.assertEqual(sum(item["sales_count"] for item in items), self.metrics["sales_count"])
        self.assertEqual(total(item["units_sold"] for item in items), self.metrics["units_sold"])
        self.assertEqual(total(item["revenue"] for item in with_cost), self.metrics["revenue_with_cost"])
        self.assertEqual(total(item["gross_profit"] for item in with_cost), self.metrics["gross_profit"])
        # Продуктът без себестойност има gross_profit = None, а не 0.
        self.assertEqual([item["gross_profit"] for item in items if not item["has_cost"]], [None])
