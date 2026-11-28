"""API за анализ: права, изолация, параметри, формат на отговора (Decimal като низ, null при липса на данни)."""
from datetime import date, timedelta

from django.urls import reverse
from django.utils import timezone

from tests.data_helpers import make_expense, make_product, make_sale, sofia
from tests.test_businesses_api import BusinessAPITestCase

ENDPOINTS = ("overview", "sales", "products")
MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


def url(name, business_pk):
    return reverse(f"analytics:{name}", kwargs={"business_pk": business_pk})


class AnalyticsAccessTests(BusinessAPITestCase):
    def test_anonymous_gets_403(self):
        for name in ENDPOINTS:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(url(name, self.business.pk)).status_code, 403)

    def test_non_member_gets_404(self):
        self.login(self.stranger)
        for name in ENDPOINTS:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(url(name, self.business.pk)).status_code, 404)
                self.assertEqual(self.client.get(url(name, 999999)).status_code, 404)

    def test_all_roles_can_read(self):
        for user in (self.viewer, self.editor, self.owner):
            self.login(user)
            for name in ENDPOINTS:
                with self.subTest(user=user.email, name=name):
                    self.assertEqual(self.client.get(url(name, self.business.pk)).status_code, 200)

    def test_read_only(self):
        self.login(self.owner)
        for name in ENDPOINTS:
            with self.subTest(name=name):
                self.assertEqual(self.client.post(url(name, self.business.pk), {}).status_code, 405)
                self.assertEqual(self.client.delete(url(name, self.business.pk)).status_code, 405)

    def test_viewer_write_is_403(self):
        self.login(self.viewer)
        self.assertEqual(self.client.post(url("overview", self.business.pk), {}).status_code, 403)


class AnalyticsParamsTests(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        self.login(self.viewer)

    def get(self, name, **params):
        return self.client.get(url(name, self.business.pk), params)

    def test_default_period_is_last_30_days(self):
        today = timezone.localdate()
        body = self.get("overview").json()
        self.assertEqual(body["period"]["date_to"], today.isoformat())
        self.assertEqual(body["period"]["date_from"], (today - timedelta(days=29)).isoformat())
        self.assertEqual(body["period"]["days"], 30)

    def test_only_date_to(self):
        body = self.get("overview", date_to="2026-03-31").json()
        self.assertEqual(body["period"], {"date_from": "2026-03-02", "date_to": "2026-03-31", "days": 30})

    def test_only_date_from(self):
        body = self.get("overview", date_from="2026-03-01").json()
        self.assertEqual(body["period"]["date_to"], max(date(2026, 3, 1), timezone.localdate()).isoformat())

    def test_invalid_dates(self):
        for params in ({"date_from": "01.03.2026"}, {"date_to": "2026-02-30"}):
            with self.subTest(params=params):
                response = self.get("overview", **params)
                self.assertEqual(response.status_code, 400)

    def test_date_from_after_date_to(self):
        response = self.get("overview", date_from="2026-03-02", date_to="2026-03-01")
        self.assertEqual(response.status_code, 400)
        self.assertIn("date_to", response.json())

    def test_period_too_long(self):
        self.assertEqual(self.get("overview", date_from="2010-01-01", date_to="2026-03-01").status_code, 400)
        # Дневната динамика е до 366 дни, месечната — до 10 години.
        self.assertEqual(self.get("sales", date_from="2025-01-01", date_to="2026-03-01").status_code, 400)
        self.assertEqual(
            self.get("sales", date_from="2025-01-01", date_to="2026-03-01", granularity="month").status_code, 200
        )

    def test_invalid_choices_and_limit(self):
        self.assertEqual(self.get("sales", granularity="year").status_code, 400)
        self.assertEqual(self.get("products", order_by="name").status_code, 400)
        for limit in ("0", "51", "abc"):
            with self.subTest(limit=limit):
                self.assertEqual(self.get("products", limit=limit).status_code, 400)


class AnalyticsResponseTests(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        self.login(self.viewer)
        bread = make_product(self.business, name="Хляб", price="2.50", cost="1.00")
        coffee = make_product(self.business, name="Кафе", price="1.50", cost=None)
        make_sale(bread, quantity="4", sold_at=sofia(2026, 3, 2, 9, 0))  # 10.00
        make_sale(coffee, quantity="2", sold_at=sofia(2026, 3, 31, 23, 30))  # 3.00
        make_sale(bread, quantity="2", sold_at=sofia(2026, 2, 10, 9, 0))  # 5.00 — предходен период
        make_expense(self.business, amount="4.00", category="rent", expense_date=date(2026, 3, 5))
        # Данни на чужд бизнес не трябва да влизат никъде.
        foreign = make_product(self.other_business, name="Хляб", price="2.50", cost="1.00")
        make_sale(foreign, quantity="1000", sold_at=sofia(2026, 3, 2, 9, 0))
        make_expense(self.other_business, amount="1000.00", expense_date=date(2026, 3, 5))

    def get(self, name, **params):
        response = self.client.get(url(name, self.business.pk), {**MARCH, **params})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_overview(self):
        body = self.get("overview")
        metrics = body["metrics"]
        self.assertEqual(body["currency"], "EUR")
        self.assertEqual(body["previous_period"], {"date_from": "2026-01-29", "date_to": "2026-02-28", "days": 31})
        self.assertEqual(
            metrics["revenue"], {"value": "13.00", "previous": "5.00", "change": "8.00", "change_pct": "160.0"}
        )
        self.assertEqual(metrics["sales_count"]["value"], 2)
        self.assertEqual(metrics["units_sold"]["value"], "6.000")
        self.assertEqual(metrics["average_sale_value"]["value"], "6.50")
        self.assertEqual(metrics["expenses_total"]["value"], "4.00")
        self.assertIsNone(metrics["expenses_total"]["previous"])
        self.assertEqual(metrics["cogs"]["value"], "4.00")
        self.assertEqual(metrics["gross_profit"]["value"], "6.00")
        self.assertEqual(metrics["gross_margin_pct"]["value"], "60.0")
        self.assertEqual(metrics["net_profit"]["value"], "9.00")
        self.assertIsNone(metrics["net_profit"]["previous"])
        rent = next(item for item in body["expenses_by_category"] if item["category"] == "rent")
        self.assertEqual((rent["amount"], rent["share_pct"]), ("4.00", "100.0"))
        completeness = body["data_completeness"]
        self.assertEqual(completeness["cost_coverage_pct"], "76.9")
        self.assertEqual(completeness["last_sale_date"], "2026-03-31")
        self.assertIn("partial_cost_coverage", completeness["warnings"])

    def test_category_labels_follow_language(self):
        response = self.client.get(url("overview", self.business.pk), MARCH, HTTP_ACCEPT_LANGUAGE="en")
        labels = {item["category"]: item["label"] for item in response.json()["expenses_by_category"]}
        self.assertEqual(labels["rent"], "Rent")

    def test_empty_period_returns_nulls(self):
        body = self.get("overview", date_from="2025-01-01", date_to="2025-01-31")
        self.assertIsNone(body["metrics"]["revenue"]["value"])
        self.assertEqual(body["metrics"]["sales_count"]["value"], 0)
        self.assertIsNone(body["metrics"]["net_profit"]["value"])
        self.assertIn("no_sales_in_period", body["data_completeness"]["warnings"])

    def test_sales_timeseries(self):
        body = self.get("sales", granularity="week")
        self.assertEqual(body["granularity"], "week")
        points = body["points"]
        self.assertEqual(points[0]["start"], "2026-03-01")
        self.assertEqual(points[0]["end"], "2026-03-01")
        self.assertIsNone(points[0]["revenue"])
        self.assertEqual(points[1]["revenue"], "10.00")
        self.assertEqual(points[1]["expenses"], "4.00")
        self.assertEqual(points[1]["net_profit"], "6.00")
        self.assertEqual(points[-1]["revenue"], "3.00")

    def test_sales_timeseries_default_is_daily(self):
        body = self.get("sales")
        self.assertEqual(body["granularity"], "day")
        self.assertEqual(len(body["points"]), 31)

    def test_top_products(self):
        body = self.get("products", order_by="gross_profit", limit="1")
        self.assertEqual(body["total_revenue"], "13.00")
        self.assertEqual(body["products_sold"], 2)
        self.assertEqual(len(body["results"]), 1)
        item = body["results"][0]
        self.assertEqual((item["name"], item["revenue"], item["gross_profit"]), ("Хляб", "10.00", "6.00"))
        self.assertEqual(item["revenue_share_pct"], "76.9")
