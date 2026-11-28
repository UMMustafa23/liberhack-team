"""Business Health Score: прагове, преразпределение на теглата, липсващи данни, настройки, API."""
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.businesses.models import Business
from services.analytics.health import (
    build_config,
    count_working_days,
    expense_control,
    factors,
    health_score,
    linear_score,
    profitability,
    sales_trend,
    status_for,
)
from services.analytics.periods import Period
from tests.data_helpers import make_expense, make_product, make_review, make_sale, sofia
from tests.test_businesses_api import BusinessAPITestCase

MARCH = Period(date(2026, 3, 1), date(2026, 3, 31))


def by_component(result):
    return {item["component"]: item for item in result["components"]}


class ScoringRulesTests(SimpleTestCase):
    def test_linear_score_is_clamped_to_0_100(self):
        bad, good = Decimal("0"), Decimal("20")
        cases = [("-5", "0"), ("0", "0"), ("10", "50"), ("20", "100"), ("35", "100")]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(linear_score(Decimal(value), bad, good), Decimal(expected))
        # Обърната скала (по-малко е по-добре): 25 → 0, 0 → 100.
        self.assertEqual(linear_score(Decimal("12"), Decimal("25"), Decimal("0")), Decimal("52"))
        self.assertEqual(linear_score(Decimal("-10"), Decimal("25"), Decimal("0")), Decimal("100"))
        self.assertIsNone(linear_score(None, bad, good))

    def test_status_boundaries(self):
        thresholds = build_config({})["status_thresholds"]
        cases = [("70", "good"), ("69.9", "needs_improvement"), ("40", "needs_improvement"), ("39.9", "high_risk")]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(status_for(Decimal(value), thresholds), expected)
        self.assertEqual(status_for(None, thresholds), "insufficient_data")

    def test_count_working_days_matches_day_by_day(self):
        weekdays = {0, 1, 2, 3, 4}
        for start, days in ((date(2026, 3, 1), 31), (date(2026, 3, 4), 10), (date(2026, 3, 7), 2)):
            with self.subTest(start=start, days=days):
                period = Period(start, start + timedelta(days=days - 1))
                expected = sum(1 for i in range(days) if (start + timedelta(days=i)).weekday() in weekdays)
                self.assertEqual(count_working_days(period, weekdays), expected)


class ConfigTests(SimpleTestCase):
    def test_invalid_config_is_rejected(self):
        cases = {
            "negative weight": {"components": {"sales": {"weight": -1}}},
            "bad equals good": {"components": {"profitability": {"bad": 10, "good": 10}}},
            "not a number": {"components": {"sales": {"good": "abc"}}},
            "unknown component": {"components": {"marketing": {"weight": 10}}},
            "unknown key": {"components": {"sales": {"weigth": 10}}},
            "all weights zero": {
                "components": {name: {"weight": 0} for name in
                               ("sales", "expenses", "profitability", "sales_trend", "customer_rating")}
            },
            "thresholds order": {"status_thresholds": {"good": 30, "needs_improvement": 40}},
            "min_reviews zero": {"min_reviews": 0},
            "completeness above 100": {"min_completeness_pct": 120},
            "bad category override": {"category_overrides": {"bakery": {"profitability": {"bad": 5, "good": 5}}}},
        }
        for name, raw in cases.items():
            with self.subTest(name):
                with self.assertRaises(ImproperlyConfigured):
                    build_config(raw)

    def test_category_override_changes_only_that_category(self):
        raw = {"category_overrides": {"bakery": {"profitability": {"good": 15}}}}
        self.assertEqual(build_config(raw, "bakery")["components"]["profitability"]["good"], Decimal("15"))
        self.assertEqual(build_config(raw, "cafe")["components"]["profitability"]["good"], Decimal("20"))


def metrics(revenue, expenses, net_margin_pct=None):
    """Минималният речник от period_metrics, нужен на компонентите."""
    revenue = None if revenue is None else Decimal(revenue)
    expenses = None if expenses is None else Decimal(expenses)
    net_profit = revenue - expenses if revenue is not None and expenses is not None else None
    margin = None if net_margin_pct is None else Decimal(net_margin_pct)
    return {"revenue": revenue, "expenses_total": expenses, "net_profit": net_profit, "net_margin_pct": margin}


class ComponentTests(SimpleTestCase):
    def test_components_and_exclusions(self):
        config = build_config({})["components"]

        def score(name, value):
            return linear_score(value, config[name]["bad"], config[name]["good"])

        # Загуба: −30 % марж дава 0 точки, не отрицателни.
        value, reason, _ = profitability(metrics("100.00", "130.00", "-30.0"))
        self.assertEqual((value, reason), (Decimal("-30.0"), None))
        self.assertEqual(score("profitability", value), Decimal("0"))
        self.assertEqual(profitability(metrics("0.00", "10.00"))[1], "zero_revenue")

        # Разходите растат по-бавно от приходите → −10 п.п. → 100 точки (ограничено).
        value, reason, details = expense_control(metrics("110.00", "50.00"), metrics("100.00", "50.00"))
        self.assertEqual((value, reason), (Decimal("-10.0"), None))
        self.assertEqual(details, {"expenses_change_pct": Decimal("0.0"), "revenue_change_pct": Decimal("10.0")})
        self.assertEqual(score("expenses", value), Decimal("100"))
        # Разходи +30 %, приходи −10 % → 40 п.п. → 0 точки.
        value, _, _ = expense_control(metrics("90.00", "65.00"), metrics("100.00", "50.00"))
        self.assertEqual(value, Decimal("40.0"))
        self.assertEqual(score("expenses", value), Decimal("0"))

        # Нулеви приходи в предходния период (безплатни продажби): няма база за сравнение.
        self.assertEqual(
            expense_control(metrics("50.00", "20.00"), metrics("0.00", "20.00"))[1], "no_previous_period_data"
        )
        self.assertEqual(sales_trend(metrics("50.00", None), metrics("0.00", None))[1], "no_previous_period_sales")

    def test_factors_order_and_boundaries(self):
        def item(name, score, weight, available=True):
            return {
                "component": name,
                "metric": name,
                "value": None,
                "score": Decimal(score),
                "effective_weight_pct": Decimal(weight),
                "available": available,
            }

        result = factors(
            [
                item("a", "90", "20"),  # +8.0
                item("b", "10", "40"),  # −16.0
                item("c", "55", "40"),  # неутрален
                item("d", "100", "0"),  # тегло 0 — не влияе
                item("e", "40", "10"),  # 40 е неутрално (граница)
                item("f", "70", "10"),  # 70 вече е положително: +2.0
                item("g", "0", "30", available=False),
            ]
        )
        self.assertEqual(
            [(f["code"], f["impact"]) for f in result],
            [("b_negative", Decimal("-16.0")), ("a_positive", Decimal("8.0")), ("f_positive", Decimal("2.0"))],
        )


class HealthScoreTests(TestCase):
    def setUp(self):
        # Работи само в понеделник: в март 2026 това са 2, 9, 16, 23 и 30 март.
        self.business = Business.objects.create(name="Пекарна", working_days=[0])
        self.product = make_product(self.business, price="10.00", cost="4.00")
        # Предходен период (29.01–28.02): приходи 100, разходи 50.
        make_sale(self.product, quantity="10", sold_at=sofia(2026, 2, 9, 10, 0))
        make_expense(self.business, amount="50.00", expense_date=date(2026, 2, 9))

    def add_march_data(self):
        # 3 от 5 понеделника с продажби → 60 %; приходи 120 (+20 %); разходи 66 (+32 %).
        for day in (2, 9, 16):
            make_sale(self.product, quantity="4", sold_at=sofia(2026, 3, day, 10, 0))
        make_expense(self.business, amount="66.00", expense_date=date(2026, 3, 5))

    def test_missing_component_weight_is_redistributed(self):
        self.add_march_data()
        make_review(self.business, rating=5, review_date=date(2026, 3, 3))
        make_review(self.business, rating=4, review_date=date(2026, 3, 4))  # 2 < 3 отзива

        result = health_score(self.business, MARCH)
        parts = by_component(result)

        self.assertEqual(parts["sales"]["value"], Decimal("60.0"))
        self.assertEqual(parts["sales"]["score"], Decimal("60.0"))
        self.assertEqual(parts["expenses"]["value"], Decimal("12.0"))  # 32 − 20 п.п.
        self.assertEqual(parts["expenses"]["score"], Decimal("52.0"))
        self.assertEqual(parts["profitability"]["value"], Decimal("45.0"))
        self.assertEqual(parts["profitability"]["score"], Decimal("100.0"))  # ограничено до 100
        self.assertEqual(parts["sales_trend"]["score"], Decimal("100.0"))

        rating = parts["customer_rating"]
        self.assertFalse(rating["available"])
        self.assertEqual(rating["excluded_reason"], "not_enough_reviews")
        self.assertIsNone(rating["score"])  # не 0
        self.assertIsNone(rating["effective_weight_pct"])

        # Налични тегла 85 от 100: (60·20 + 52·20 + 100·25 + 100·20) / 85 = 79,29.
        self.assertEqual(result["overall_score"], Decimal("79.3"))
        self.assertEqual(result["status"], "good")
        self.assertEqual(result["data_completeness"]["completeness_pct"], Decimal("85.0"))
        self.assertEqual(parts["sales"]["weight_pct"], Decimal("20.0"))
        self.assertEqual(parts["sales"]["effective_weight_pct"], Decimal("23.5"))  # 20 / 85
        self.assertEqual(parts["profitability"]["contribution"], Decimal("29.4"))  # 100 · 25 / 85
        self.assertEqual(
            result["data_completeness"]["missing_components"],
            [{"component": "customer_rating", "reason": "not_enough_reviews"}],
        )
        self.assertEqual([f["code"] for f in result["factors"]], ["profitability_positive", "sales_trend_positive"])

        # Третият отзив включва компонента: средно 4,00 → (4 − 3) / 1,7 = 58,8 точки.
        make_review(self.business, rating=3, review_date=date(2026, 3, 5))
        result = health_score(self.business, MARCH)
        self.assertEqual(by_component(result)["customer_rating"]["score"], Decimal("58.8"))
        self.assertEqual(result["data_completeness"]["completeness_pct"], Decimal("100.0"))

    def test_no_sales_after_earlier_sales_is_zero_not_missing(self):
        result = health_score(self.business, MARCH)
        parts = by_component(result)
        self.assertEqual(parts["sales"]["score"], Decimal("0.0"))
        self.assertEqual(parts["sales_trend"]["value"], Decimal("-100.0"))
        self.assertEqual(parts["sales_trend"]["score"], Decimal("0.0"))
        self.assertEqual(parts["profitability"]["excluded_reason"], "no_sales_in_period")
        # Точно 40 % пълнота стига (границата е включена).
        self.assertEqual(result["data_completeness"]["completeness_pct"], Decimal("40.0"))
        self.assertEqual(result["overall_score"], Decimal("0.0"))
        self.assertEqual(result["status"], "high_risk")

    def test_insufficient_data(self):
        business = Business.objects.create(name="Ново кафе")
        for rating in (5, 5, 5):
            make_review(business, rating=rating, review_date=date(2026, 3, 10))
        result = health_score(business, MARCH)
        self.assertIsNone(result["overall_score"])
        self.assertEqual(result["status"], "insufficient_data")
        self.assertEqual(result["data_completeness"]["completeness_pct"], Decimal("15.0"))
        # Оценките на наличните компоненти все пак се връщат.
        self.assertEqual(by_component(result)["customer_rating"]["score"], Decimal("100.0"))
        reasons = {m["component"]: m["reason"] for m in result["data_completeness"]["missing_components"]}
        self.assertEqual(reasons["sales"], "no_sales_history")
        self.assertEqual(reasons["sales_trend"], "no_previous_period_sales")

    @override_settings(HEALTH_SCORE={"components": {"profitability": {"weight": 0}}})
    def test_weights_come_from_settings(self):
        self.add_march_data()
        result = health_score(self.business, MARCH)
        # Без profitability: (60·20 + 52·20 + 100·20) / 60 = 70,67.
        self.assertEqual(result["overall_score"], Decimal("70.7"))
        self.assertEqual(by_component(result)["profitability"]["contribution"], Decimal("0.0"))


def health_url(business_pk):
    return reverse("analytics:health-score", kwargs={"business_pk": business_pk})


class HealthScoreAPITests(BusinessAPITestCase):
    def test_access_and_response(self):
        self.assertEqual(self.client.get(health_url(self.business.pk)).status_code, 403)
        self.login(self.stranger)
        self.assertEqual(self.client.get(health_url(self.business.pk)).status_code, 404)

        self.login(self.viewer)
        response = self.client.get(health_url(self.business.pk), {"date_from": "2026-03-01", "date_to": "2026-03-31"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "insufficient_data")
        self.assertEqual(body["previous_period"]["days"], 31)
        self.assertEqual(body["components"][0]["thresholds"], {"bad": "30", "good": "80"})

    def test_invalid_period(self):
        self.login(self.viewer)
        for params in ({"date_from": "2026-03-31", "date_to": "2026-03-01"}, {"date_from": "31.03.2026"}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(health_url(self.business.pk), params).status_code, 400)

    def test_working_days_validation(self):
        self.login(self.owner)
        url = reverse("businesses:business-detail", kwargs={"pk": self.business.pk})
        for value in ([], [7], ["mon"]):
            with self.subTest(value=value):
                self.assertEqual(self.client.patch(url, {"working_days": value}).status_code, 400)
        response = self.client.patch(url, {"working_days": [4, 0, 0]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["working_days"], [0, 4])
