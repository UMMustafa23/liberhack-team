"""Тестове за моделите Product, Sale, Expense, Review: ограничения в БД, total_amount, админ панел."""
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import RestrictedError
from django.test import TestCase
from django.urls import reverse

from apps.businesses.models import Business, DataSource
from apps.expenses.models import Expense
from apps.products.models import Product
from apps.reviews.models import Review
from apps.sales.models import Sale, compute_total
from tests.data_helpers import make_expense, make_product, make_review, make_sale, sofia

User = get_user_model()


class DataModelTestCase(TestCase):
    def setUp(self):
        self.business = Business.objects.create(name="Пекарна Слънце")
        self.other_business = Business.objects.create(name="Кафе Ъгъла")
        self.product = make_product(self.business)

    def assert_integrity_error(self, func):
        with self.assertRaises(IntegrityError), transaction.atomic():
            func()


class ProductModelTests(DataModelTestCase):
    def test_defaults(self):
        self.assertTrue(self.product.is_active)
        self.assertEqual(str(self.product), "Хляб")

    def test_unit_cost_may_be_unknown(self):
        product = make_product(self.business, name="Торта", cost=None)
        self.assertIsNone(product.unit_cost)

    def test_name_unique_per_business_case_insensitive(self):
        self.assert_integrity_error(lambda: make_product(self.business, name="хляб"))

    def test_same_name_allowed_in_other_business(self):
        make_product(self.other_business, name="Хляб")
        self.assertEqual(Product.objects.filter(name="Хляб").count(), 2)

    def test_negative_prices_rejected_by_db(self):
        self.assert_integrity_error(lambda: make_product(self.business, name="A", price="-1"))
        self.assert_integrity_error(lambda: make_product(self.business, name="B", cost="-0.01"))

    def test_product_with_sales_is_restricted(self):
        make_sale(self.product)
        with self.assertRaises(RestrictedError):
            self.product.delete()


class SaleModelTests(DataModelTestCase):
    def test_total_amount_computed_on_save(self):
        sale = make_sale(self.product, quantity="3", unit_price="2.50")
        self.assertEqual(sale.total_amount, Decimal("7.50"))
        self.assertEqual(sale.source, DataSource.MANUAL)

    def test_total_amount_rounded_half_up(self):
        # 0.125 кг × 1.00 = 0.125 → 0.13
        self.assertEqual(compute_total(Decimal("0.125"), Decimal("1.00")), Decimal("0.13"))
        sale = make_sale(self.product, quantity="1.333", unit_price="2.99")
        self.assertEqual(sale.total_amount, Decimal("3.99"))  # 3.98567

    def test_total_amount_recomputed_on_update(self):
        sale = make_sale(self.product, quantity="2", unit_price="2.50")
        sale.quantity = Decimal("4")
        sale.save(update_fields=["quantity"])
        sale.refresh_from_db()
        self.assertEqual(sale.total_amount, Decimal("10.00"))

    def test_quantity_must_be_positive(self):
        self.assert_integrity_error(lambda: make_sale(self.product, quantity="0"))
        self.assert_integrity_error(lambda: make_sale(self.product, quantity="-1"))

    def test_unit_price_non_negative(self):
        self.assert_integrity_error(lambda: make_sale(self.product, unit_price="-1"))

    def test_clean_rejects_product_of_other_business(self):
        sale = Sale(
            business=self.other_business,
            product=self.product,
            quantity=Decimal("1"),
            unit_price=Decimal("1"),
            sold_at=sofia(2026, 3, 1, 10, 0),
        )
        with self.assertRaises(ValidationError) as ctx:
            sale.full_clean()
        self.assertIn("product", ctx.exception.message_dict)

    def test_deleting_business_deletes_its_data(self):
        make_sale(self.product)
        make_expense(self.business)
        make_review(self.business)
        self.business.delete()
        self.assertFalse(Sale.objects.exists())
        self.assertFalse(Product.objects.exists())
        self.assertFalse(Expense.objects.exists())
        self.assertFalse(Review.objects.exists())


class ExpenseModelTests(DataModelTestCase):
    def test_amount_must_be_positive(self):
        self.assert_integrity_error(lambda: make_expense(self.business, amount="0"))

    def test_category_must_be_valid(self):
        self.assert_integrity_error(lambda: make_expense(self.business, category="coffee"))

    def test_source_must_be_valid(self):
        self.assert_integrity_error(lambda: make_expense(self.business, source="excel"))


class ReviewModelTests(DataModelTestCase):
    def test_rating_between_1_and_5(self):
        self.assert_integrity_error(lambda: make_review(self.business, rating=0))
        self.assert_integrity_error(lambda: make_review(self.business, rating=6))
        self.assertEqual(make_review(self.business, rating=1).rating, 1)

    def test_text_is_optional(self):
        review = make_review(self.business, review_text="", review_date=date(2026, 3, 2))
        review.full_clean()


class DataAdminTests(DataModelTestCase):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser(email="admin@example.com", password="Test-Only-Pass-123")
        self.client.force_login(self.admin)
        self.sale = make_sale(self.product)
        make_expense(self.business)
        make_review(self.business)

    def test_changelist_and_add_pages_load(self):
        for model in ("products/product", "sales/sale", "expenses/expense", "reviews/review"):
            app, name = model.split("/")
            with self.subTest(model=model):
                self.assertEqual(self.client.get(reverse(f"admin:{app}_{name}_changelist")).status_code, 200)
                self.assertEqual(self.client.get(reverse(f"admin:{app}_{name}_add")).status_code, 200)
        url = reverse("admin:sales_sale_change", args=[self.sale.pk])
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_rejects_sale_with_product_of_other_business(self):
        response = self.client.post(
            reverse("admin:sales_sale_add"),
            {
                "business": self.other_business.pk,
                "product": self.product.pk,
                "quantity": "1",
                "unit_price": "2.50",
                "sold_at_0": "2026-03-01",
                "sold_at_1": "10:00:00",
                "source": "manual",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["adminform"].form.errors.get("product"))
        self.assertEqual(Sale.objects.count(), 1)
