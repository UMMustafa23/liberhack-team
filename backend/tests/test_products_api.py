"""API на продуктите: CRUD, права, изолация, уникално име, филтри, пагинация."""
from apps.products.models import Product
from tests.data_helpers import CommonResourceAPITests, ids, make_product, make_sale
from tests.test_businesses_api import BusinessAPITestCase


class ProductAPITests(CommonResourceAPITests, BusinessAPITestCase):
    resource = "product"
    model = Product
    patch_payload = {"selling_price": "3.20"}

    def make_obj(self, business):
        return make_product(business, name=f"Хляб {business.pk}")

    def create_payload(self):
        return {"name": f"Козунак {Product.objects.count()}", "selling_price": "12.00", "unit_cost": "5.50"}

    def test_create_returns_all_fields(self):
        self.login(self.editor)
        response = self.client.post(
            self.url_list(),
            {"name": "  Кроасан  ", "selling_price": "1.80", "category": "Тестени"},
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["name"], "Кроасан")
        self.assertEqual(body["selling_price"], "1.80")
        self.assertIsNone(body["unit_cost"])  # неизвестна себестойност ≠ 0
        self.assertTrue(body["is_active"])
        self.assertEqual(
            set(body),
            {"id", "name", "description", "category", "selling_price", "unit_cost", "is_active",
             "source", "import_batch", "created_at", "updated_at"},
        )

    def test_duplicate_name_case_insensitive_is_400(self):
        self.login(self.editor)
        response = self.client.post(self.url_list(), {"name": self.mine.name.upper(), "selling_price": "1"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("name", response.json())

    def test_rename_to_own_name_is_ok_and_to_other_name_is_400(self):
        other = make_product(self.business, name="Баница")
        self.login(self.editor)
        self.assertEqual(self.client.patch(self.url_detail(self.mine), {"name": self.mine.name}).status_code, 200)
        self.assertEqual(self.client.patch(self.url_detail(other), {"name": self.mine.name}).status_code, 400)

    def test_same_name_as_foreign_business_product_is_ok(self):
        self.login(self.editor)
        response = self.client.post(self.url_list(), {"name": self.foreign.name, "selling_price": "1"})
        self.assertEqual(response.status_code, 201)

    def test_negative_or_invalid_prices_are_400(self):
        self.login(self.editor)
        for payload in (
            {"name": "A", "selling_price": "-1"},
            {"name": "B", "selling_price": "1", "unit_cost": "-0.5"},
            {"name": "C", "selling_price": "abc"},
            {"name": "D", "selling_price": "1.999"},
            {"name": "E"},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(self.url_list(), payload).status_code, 400)

    def test_product_with_sales_cannot_be_deleted(self):
        make_sale(self.mine)
        self.login(self.owner)
        response = self.client.delete(self.url_detail(self.mine))
        self.assertEqual(response.status_code, 409)
        self.assertTrue(Product.objects.filter(pk=self.mine.pk).exists())
        # Вместо изтриване — деактивиране.
        self.assertEqual(self.client.patch(self.url_detail(self.mine), {"is_active": False}).status_code, 200)

    def test_filters(self):
        cake = make_product(self.business, name="Шоколадова торта", category="Торти", is_active=False)
        self.login(self.viewer)
        self.assertEqual(ids(self.client.get(self.url_list(), {"is_active": "false"})), [cake.pk])
        self.assertEqual(ids(self.client.get(self.url_list(), {"is_active": "true"})), [self.mine.pk])
        self.assertEqual(ids(self.client.get(self.url_list(), {"category": "торти"})), [cake.pk])
        self.assertEqual(ids(self.client.get(self.url_list(), {"search": "шоколад"})), [cake.pk])
        self.assertEqual(self.client.get(self.url_list(), {"is_active": "maybe"}).status_code, 400)

    def test_filters_do_not_affect_detail(self):
        self.login(self.viewer)
        response = self.client.get(self.url_detail(self.mine), {"is_active": "maybe"})
        self.assertEqual(response.status_code, 200)

    def test_page_size(self):
        for i in range(5):
            make_product(self.business, name=f"Продукт {i}")
        self.login(self.viewer)
        body = self.client.get(self.url_list(), {"page_size": 2, "page": 2}).json()
        self.assertEqual(body["count"], 6)
        self.assertEqual(len(body["results"]), 2)
        self.assertIsNotNone(body["next"])
        self.assertIsNotNone(body["previous"])
        # page_size над максимума (200) се ограничава, не е грешка.
        self.assertEqual(self.client.get(self.url_list(), {"page_size": 5000}).status_code, 200)
        self.assertEqual(self.client.get(self.url_list(), {"page": 99}).status_code, 404)
