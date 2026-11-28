"""API на продажбите: total_amount, продукт от същия бизнес, филтри по дати (Europe/Sofia), права, изолация."""
from decimal import Decimal

from apps.sales.models import Sale
from tests.data_helpers import CommonResourceAPITests, ids, make_product, make_sale, sofia
from tests.test_businesses_api import BusinessAPITestCase


class SaleAPITests(CommonResourceAPITests, BusinessAPITestCase):
    resource = "sale"
    model = Sale
    patch_payload = {"quantity": "5"}

    def setUp(self):
        self.products = {}
        super().setUp()

    def product_for(self, business):
        if business.pk not in self.products:
            self.products[business.pk] = make_product(business, name=f"Хляб {business.pk}", price="2.50")
        return self.products[business.pk]

    def make_obj(self, business):
        return make_sale(self.product_for(business), quantity="2")

    def create_payload(self):
        return {
            "product": self.product_for(self.business).pk,
            "quantity": "3",
            "unit_price": "2.00",
            "sold_at": "2026-03-05T10:30:00+02:00",
        }

    def test_create_computes_total_and_ignores_client_total(self):
        self.login(self.editor)
        payload = {**self.create_payload(), "total_amount": "999.99"}
        response = self.client.post(self.url_list(), payload)
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["total_amount"], "6.00")
        self.assertEqual(body["product_name"], self.product_for(self.business).name)
        self.assertEqual(body["source"], "manual")

    def test_unit_price_defaults_to_product_price(self):
        self.login(self.editor)
        payload = self.create_payload()
        del payload["unit_price"]
        payload["quantity"] = "0.5"
        body = self.client.post(self.url_list(), payload).json()
        self.assertEqual(body["unit_price"], "2.50")
        self.assertEqual(body["total_amount"], "1.25")

    def test_patch_recomputes_total(self):
        self.login(self.editor)
        response = self.client.patch(self.url_detail(self.mine), {"quantity": "4", "unit_price": "3.00"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_amount"], "12.00")
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.total_amount, Decimal("12.00"))

    def test_product_of_other_business_is_400(self):
        self.login(self.owner)
        foreign_product = self.product_for(self.other_business)
        response = self.client.post(self.url_list(), {**self.create_payload(), "product": foreign_product.pk})
        self.assertEqual(response.status_code, 400)
        self.assertIn("product", response.json())
        response = self.client.patch(self.url_detail(self.mine), {"product": foreign_product.pk})
        self.assertEqual(response.status_code, 400)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.product, self.product_for(self.business))

    def test_invalid_values_are_400(self):
        self.login(self.editor)
        for override in (
            {"quantity": "0"},
            {"quantity": "-1"},
            {"unit_price": "-1"},
            {"unit_price": None},
            {"sold_at": "not-a-date"},
            {"product": None},
        ):
            with self.subTest(override=override):
                response = self.client.post(self.url_list(), {**self.create_payload(), **override})
                self.assertEqual(response.status_code, 400, response.content)

    def test_date_filter_uses_sofia_day_boundaries(self):
        product = self.product_for(self.business)
        late_evening = make_sale(product, sold_at=sofia(2026, 3, 1, 23, 30))  # 21:30 UTC
        after_midnight = make_sale(product, sold_at=sofia(2026, 3, 2, 0, 10))  # 22:10 UTC на 1 март
        self.login(self.viewer)
        response = self.client.get(self.url_list(), {"date_from": "2026-03-01", "date_to": "2026-03-01"})
        self.assertEqual(response.status_code, 200)
        # self.mine е 2026-03-01 12:00 (по подразбиране).
        self.assertCountEqual(ids(response), [late_evening.pk, self.mine.pk])
        response = self.client.get(self.url_list(), {"date_from": "2026-03-02"})
        self.assertEqual(ids(response), [after_midnight.pk])

    def test_bad_date_params_are_400(self):
        self.login(self.viewer)
        self.assertEqual(self.client.get(self.url_list(), {"date_from": "01.03.2026"}).status_code, 400)
        self.assertEqual(self.client.get(self.url_list(), {"date_to": "2026-02-30"}).status_code, 400)
        response = self.client.get(self.url_list(), {"date_from": "2026-03-02", "date_to": "2026-03-01"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("date_to", response.json())

    def test_product_and_source_filters(self):
        cake = make_product(self.business, name="Торта", price="30")
        cake_sale = make_sale(cake)
        imported = make_sale(self.product_for(self.business), source="import")
        self.login(self.viewer)
        self.assertEqual(ids(self.client.get(self.url_list(), {"product": cake.pk})), [cake_sale.pk])
        self.assertEqual(ids(self.client.get(self.url_list(), {"source": "import"})), [imported.pk])
        self.assertEqual(self.client.get(self.url_list(), {"source": "excel"}).status_code, 400)
        self.assertEqual(self.client.get(self.url_list(), {"product": "abc"}).status_code, 400)
        # Чужд продукт във филтъра просто не дава резултати.
        foreign_product = self.product_for(self.other_business)
        self.assertEqual(ids(self.client.get(self.url_list(), {"product": foreign_product.pk})), [])

    def test_ordering_newest_first(self):
        older = make_sale(self.product_for(self.business), sold_at=sofia(2026, 1, 1, 9, 0))
        newer = make_sale(self.product_for(self.business), sold_at=sofia(2026, 5, 1, 9, 0))
        self.login(self.viewer)
        self.assertEqual(ids(self.client.get(self.url_list())), [newer.pk, self.mine.pk, older.pk])
