"""API на ценовия асистент: права, изолация, валидация, основните числа на симулатора."""
from django.urls import reverse

from tests.data_helpers import make_product, make_sale, sofia
from tests.test_businesses_api import BusinessAPITestCase

MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


def pricing_url(business_pk):
    return reverse("analytics:pricing", kwargs={"business_pk": business_pk})


def simulate_url(business_pk):
    return reverse("analytics:pricing-simulate", kwargs={"business_pk": business_pk})


class PricingAPITests(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        self.product = make_product(self.business, name="Торта", price="10.00", cost="6.00")
        make_sale(self.product, quantity="10", sold_at=sofia(2026, 3, 10, 12, 0))
        self.foreign = make_product(self.other_business, name="Торта", price="10.00", cost="6.00")

    def simulate(self, **payload):
        body = {"product_id": self.product.pk, **MARCH, **payload}
        return self.client.post(simulate_url(self.business.pk), body, format="json")

    def test_access(self):
        self.assertEqual(self.client.get(pricing_url(self.business.pk)).status_code, 403)
        self.assertEqual(self.simulate(new_price="12").status_code, 403)
        self.login(self.stranger)
        self.assertEqual(self.client.get(pricing_url(self.business.pk)).status_code, 404)
        self.assertEqual(self.simulate(new_price="12").status_code, 404)

    def test_viewer_can_simulate_without_changing_data(self):
        self.login(self.viewer)
        self.assertEqual(self.client.get(pricing_url(self.business.pk)).status_code, 200)
        response = self.simulate(new_price="12", unit_cost="7")
        self.assertEqual(response.status_code, 200, response.content)
        self.product.refresh_from_db()
        self.assertEqual(str(self.product.selling_price), "10.00")
        self.assertEqual(str(self.product.unit_cost), "6.00")
        self.assertEqual(self.client.get(simulate_url(self.business.pk)).status_code, 405)

    def test_foreign_product_is_not_found(self):
        self.login(self.owner)
        response = self.simulate(product_id=self.foreign.pk, new_price="12")
        self.assertEqual(response.status_code, 400)
        self.assertIn("product_id", response.json())

    def test_target_margin_validation(self):
        self.login(self.viewer)
        for value in ("100", "-1", "abc", "12.345"):
            with self.subTest(value=value):
                response = self.client.get(pricing_url(self.business.pk), {"target_margin_pct": value})
                self.assertEqual(response.status_code, 400)
                self.assertIn("target_margin_pct", response.json())
        self.assertEqual(self.simulate(new_price="-1").status_code, 400)

    def test_pricing_list(self):
        make_product(self.business, name="Кафе", price="2.00", cost=None)
        self.login(self.viewer)
        body = self.client.get(pricing_url(self.business.pk), MARCH).json()
        self.assertEqual(body["target_margin_pct"], "30.00")
        cake, coffee = body["results"]  # без себестойност — накрая
        self.assertEqual(cake["unit_cost"], "6.00")
        self.assertEqual(cake["gross_margin_pct"], "40.0")
        self.assertEqual(cake["target_price"], "8.58")  # 6 / 0.7 = 8.5714… → нагоре
        self.assertEqual(cake["target_margin_actual_pct"], "30.06")
        self.assertEqual(cake["status"], "on_target")
        self.assertEqual(cake["history"]["units_sold"], "10.000")
        self.assertEqual(coffee["status"], "no_cost")
        self.assertIsNone(coffee["target_price"])
        self.assertIn("products_without_cost", body["warnings"])

    def test_simulation_impact(self):
        self.login(self.viewer)
        body = self.simulate(new_price="12").json()
        self.assertEqual(body["simulated"]["gross_margin_pct"], "50.0")
        self.assertEqual(body["change"]["gross_margin_change"], "10.0")
        impact = body["impact"]
        self.assertEqual(impact["gross_profit_current"], "40.00")
        self.assertEqual(impact["gross_profit_simulated"], "60.00")
        self.assertEqual(impact["gross_profit_change"], "20.00")
        self.assertIn("demand_elasticity_not_considered", body["warnings"])

        lower = self.simulate(new_price="8").json()["impact"]
        # Печалбата 40 при 2 на бройка изисква 20 бройки — двойно повече.
        self.assertEqual(lower["break_even_units"], "20.000")
        self.assertEqual(lower["break_even_volume_change_pct"], "100.0")

    def test_simulation_without_sales_or_cost(self):
        product = make_product(self.business, name="Кафе", price="2.00", cost=None)
        self.login(self.viewer)
        body = self.simulate(product_id=product.pk, new_price="2.50").json()
        self.assertIsNone(body["impact"])
        self.assertIsNone(body["simulated"]["gross_margin_pct"])
        self.assertIn("no_cost_data", body["warnings"])
        self.assertIn("no_sales_in_period", body["warnings"])
