"""Ценови асистент: формули, граничните стойности и закръгляне (без БД)."""
from decimal import Decimal as D

from django.test import SimpleTestCase

from services.analytics.pricing import (
    PricingStatus,
    _impact,
    pricing_status,
    target_price,
    target_pricing,
    unit_economics,
)


class TargetPriceTests(SimpleTestCase):
    def test_formula(self):
        # 7 / (1 − 0.30) = 10 точно.
        self.assertEqual(target_price(D("7.00"), D("30")), D("10.00"))

    def test_rounds_up_to_cent(self):
        self.assertEqual(target_price(D("1.00"), D("30")), D("1.43"))  # 1.428571…
        # 2.02 / 0.75 = 2.6933… → 2.70 (ROUND_HALF_UP би дал 2.69 и марж под 25 %).
        self.assertEqual(target_price(D("2.02"), D("25")), D("2.70"))
        # Точен резултат не се закръгля излишно: 2.01 / 0.75 = 2.68.
        self.assertEqual(target_price(D("2.01"), D("25")), D("2.68"))

    def test_actual_margin_never_below_target(self):
        for cost in ("0.01", "0.99", "1.00", "1.37", "12.34", "999.99"):
            for target in ("0", "1", "12.5", "30", "33.33", "50", "99.99"):
                with self.subTest(cost=cost, target=target):
                    price = target_price(D(cost), D(target))
                    self.assertGreaterEqual((price - D(cost)) / price * 100, D(target))

    def test_bounds(self):
        self.assertEqual(target_price(D("4.50"), D("0")), D("4.50"))  # 0 % — цена = себестойност
        self.assertEqual(target_price(D("0"), D("30")), D("0.00"))
        self.assertEqual(target_price(D("1.00"), D("99.99")), D("10000.00"))
        self.assertIsNone(target_price(None, D("30")))
        for invalid in ("100", "100.01", "-0.01"):
            with self.subTest(target=invalid), self.assertRaises(ValueError):
                target_price(D("1.00"), D(invalid))

    def test_target_pricing_shows_rounded_result(self):
        result = target_pricing(D("1.20"), D("1.00"), D("30"))
        self.assertEqual(result["target_price"], D("1.43"))
        self.assertEqual(result["target_unit_profit"], D("0.43"))
        # 0.43 / 1.43 = 30.0699… → 30.06 (отрязано, не 30.07).
        self.assertEqual(result["target_margin_actual_pct"], D("30.06"))
        self.assertEqual(result["price_change_to_target"], D("0.23"))
        self.assertEqual(result["price_change_to_target_pct"], D("19.2"))


class UnitEconomicsTests(SimpleTestCase):
    def test_margin_and_markup(self):
        result = unit_economics(D("10.00"), D("6.00"))
        self.assertEqual(result["unit_profit"], D("4.00"))
        self.assertEqual(result["gross_margin_pct"], D("40.0"))
        self.assertEqual(result["markup_pct"], D("66.7"))

    def test_edge_cases(self):
        zero_price = unit_economics(D("0"), D("1.00"))
        self.assertIsNone(zero_price["gross_margin_pct"])
        self.assertEqual(zero_price["markup_pct"], D("-100.0"))

        zero_cost = unit_economics(D("5.00"), D("0"))
        self.assertEqual(zero_cost["gross_margin_pct"], D("100.0"))
        self.assertIsNone(zero_cost["markup_pct"])

        no_cost = unit_economics(D("5.00"), None)
        self.assertEqual(no_cost["price"], D("5.00"))
        self.assertIsNone(no_cost["unit_cost"])
        self.assertIsNone(no_cost["unit_profit"])
        self.assertIsNone(no_cost["gross_margin_pct"])
        self.assertIsNone(no_cost["markup_pct"])

    def test_status(self):
        cases = [
            (D("5.00"), None, None, PricingStatus.NO_COST),
            (D("0"), D("1.00"), D("1.43"), PricingStatus.ZERO_PRICE),
            (D("0.90"), D("1.00"), D("1.43"), PricingStatus.BELOW_COST),
            (D("1.42"), D("1.00"), D("1.43"), PricingStatus.BELOW_TARGET),
            (D("1.43"), D("1.00"), D("1.43"), PricingStatus.ON_TARGET),
        ]
        for price, cost, target, expected in cases:
            with self.subTest(price=price, cost=cost):
                self.assertEqual(pricing_status(price, cost, target), expected)


class SimulationImpactTests(SimpleTestCase):
    """Влияние за периода при същия обем продажби (_impact), без БД."""

    def test_break_even_is_rounded_up(self):
        # Сега: 3 × (10 − 6.99) = 9.03; при 9.00 печалбата на бройка е 2.01.
        impact = _impact(D("3"), D("10.00"), D("9.00"), D("6.99"))
        self.assertEqual(impact["gross_profit_current"], D("9.03"))
        self.assertEqual(impact["gross_profit_simulated"], D("6.03"))
        self.assertEqual(impact["revenue_change"], D("-3.00"))
        # 9.03 / 2.01 = 4.4925… → 4.493 (нагоре, иначе печалбата не се достига).
        self.assertEqual(impact["break_even_units"], D("4.493"))
        self.assertEqual(impact["break_even_volume_change_pct"], D("49.8"))

    def test_loss_and_non_positive_new_profit(self):
        # Губеща текуща цена: процентът е спрямо |−2|, точка на равновесие няма.
        loss = _impact(D("2"), D("5.00"), D("7.00"), D("6.00"))
        self.assertEqual(loss["gross_profit_current"], D("-2.00"))
        self.assertEqual(loss["gross_profit_change"], D("4.00"))
        self.assertEqual(loss["gross_profit_change_pct"], D("200.0"))
        self.assertIsNone(loss["break_even_units"])
        self.assertIsNone(loss["break_even_volume_change_pct"])

        # Нова цена = себестойност: печалба 0, никакъв обем не стига.
        at_cost = _impact(D("2"), D("10.00"), D("6.00"), D("6.00"))
        self.assertEqual(at_cost["gross_profit_simulated"], D("0.00"))
        self.assertEqual(at_cost["gross_profit_change_pct"], D("-100.0"))
        self.assertIsNone(at_cost["break_even_units"])

    def test_without_cost_or_sales(self):
        no_cost = _impact(D("4"), D("2.00"), D("2.50"), None)
        self.assertEqual(no_cost["revenue_current"], D("8.00"))
        self.assertEqual(no_cost["revenue_simulated"], D("10.00"))
        for key in ("gross_profit_current", "gross_profit_simulated", "gross_profit_change",
                    "gross_profit_change_pct", "break_even_units"):
            with self.subTest(key=key):
                self.assertIsNone(no_cost[key])
        self.assertIsNone(_impact(None, D("2.00"), D("2.50"), D("1.00")))
