"""API за потвърждаване на импорт: POST .../imports/{id}/confirm/ (запис в Sale/Expense/Review/Product)."""
from datetime import date
from decimal import Decimal
from unittest import mock

from django.db import IntegrityError
from django.urls import reverse

from apps.businesses.models import DataSource
from apps.data_import.models import ImportBatch, ImportStatus
from apps.expenses.models import Expense
from apps.products.models import Product
from apps.reviews.models import Review
from apps.sales.models import Sale
from tests.data_helpers import make_expense, make_sale, sofia
from tests.test_imports_api import detail_url
from tests.test_import_validate_api import SALES, ProcessAPITestCase, validation_url

VALID_SALES = "Дата;Артикул;Бр.;Ед. цена\n01.03.2026;Хляб;2;2,50\n02.03.2026 09:15;хляб;3;\n03.03.2026;Хляб;1;4,89 лв\n"


def confirm_url(business_pk, pk):
    return reverse("imports:import-confirm", kwargs={"business_pk": business_pk, "pk": pk})


class ConfirmAPITestCase(ProcessAPITestCase):
    def validated_batch(self, content=VALID_SALES, data_type="sales", mapping=None, options=None):
        batch = self.mapped_batch(content, data_type=data_type, mapping=mapping)
        response = self.post_validate(batch, options)
        self.assertEqual(response.status_code, 200, response.content)
        batch.refresh_from_db()
        return batch

    def post_confirm(self, batch, options=None, business=None):
        return self.client.post(confirm_url((business or self.business).pk, batch.pk), options or {}, format="json")


class ConfirmSalesTests(ConfirmAPITestCase):
    def test_happy_path(self):
        batch = self.validated_batch()
        response = self.post_confirm(batch)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["imported_records"], 3)
        self.assertEqual(body["rejected_records"], 0)
        self.assertEqual(body["result"], {"imported": 3, "rejected": 0, "skipped": 0, "created_products": 0})
        self.assertIsNotNone(body["completed_at"])

        sales = list(Sale.objects.filter(business=self.business).order_by("sold_at"))
        self.assertEqual(len(sales), 3)
        self.assertTrue(all(s.source == DataSource.IMPORT and s.import_batch_id == batch.pk for s in sales))
        self.assertEqual([s.product for s in sales], [self.bread] * 3)
        self.assertEqual(sales[0].total_amount, Decimal("5.00"))
        # Без цена — продажната цена на продукта; дата и час по местно време.
        self.assertEqual(sales[1].unit_price, Decimal("2.50"))
        self.assertEqual(sales[1].sold_at, sofia(2026, 3, 2, 9, 15))
        self.assertEqual(sales[1].total_amount, Decimal("7.50"))
        # 4,89 лв → 2,50 EUR по фиксирания курс.
        self.assertEqual(sales[2].unit_price, Decimal("2.50"))

        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.COMPLETED)
        self.assertEqual(batch.validation_report["result"]["imported"], 3)

    def test_errors_block_confirm_by_default(self):
        batch = self.validated_batch(SALES)
        response = self.post_confirm(batch)
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertEqual(body["summary"]["blocking"], ["has_errors"])
        self.assertTrue(body["detail"])
        self.assertEqual(Sale.objects.count(), 0)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.VALIDATED)

    def test_skip_invalid_rows(self):
        batch = self.validated_batch(SALES)
        body = self.post_confirm(batch, {"skip_invalid_rows": True}).json()
        self.assertEqual(body["imported_records"], 1)
        self.assertEqual(body["rejected_records"], 2)
        self.assertEqual(Sale.objects.count(), 1)
        self.assertFalse(Product.objects.filter(name="Кифла").exists())

    def test_create_missing_products(self):
        batch = self.validated_batch(SALES)
        body = self.post_confirm(batch, {"create_missing_products": True, "skip_invalid_rows": True}).json()
        self.assertEqual(body["result"]["created_products"], 1)
        product = Product.objects.get(business=self.business, name="Кифла")
        self.assertEqual(product.selling_price, Decimal("0.80"))
        self.assertEqual(product.source, DataSource.IMPORT)
        self.assertEqual(product.import_batch_id, batch.pk)
        self.assertIsNone(product.unit_cost)
        self.assertEqual(product.sales.get().quantity, Decimal("1.000"))

    def test_product_not_created_when_its_rows_are_skipped(self):
        content = "Дата;Артикул;Бр.;Ед. цена\n01.03.2026;Хляб;1;2,50\n02.03.2026;Кифла;0;0,80\n"
        batch = self.validated_batch(content)
        self.assertEqual(self.post_confirm(batch, {"create_missing_products": True}).status_code, 200)
        self.assertFalse(Product.objects.filter(name="Кифла").exists())

    def test_duplicates_are_skipped(self):
        make_sale(self.bread, quantity="2", unit_price="2.50", sold_at=sofia(2026, 3, 1))
        batch = self.validated_batch()
        body = self.post_confirm(batch).json()
        self.assertEqual(body["result"], {"imported": 2, "rejected": 0, "skipped": 1, "created_products": 0})
        self.assertEqual(Sale.objects.count(), 3)

    def test_duplicates_can_be_imported(self):
        make_sale(self.bread, quantity="2", unit_price="2.50", sold_at=sofia(2026, 3, 1))
        batch = self.validated_batch()
        body = self.post_confirm(batch, {"skip_duplicates": False}).json()
        self.assertEqual(body["imported_records"], 3)
        self.assertEqual(Sale.objects.count(), 4)

    def test_same_file_twice(self):
        first = self.validated_batch()
        self.assertEqual(self.post_confirm(first).status_code, 200)
        second = self.validated_batch()
        self.assertEqual(second.validation_report["file_warnings"][0]["code"], "duplicate_file")
        self.assertEqual(second.validation_report["file_warnings"][0]["import_id"], first.pk)
        response = self.post_confirm(second)
        self.assertEqual(response.status_code, 400)
        self.assertIn("duplicate_file", response.json()["summary"]["blocking"])
        # Явно позволено и без пропускане на дубликатите — записите се удвояват.
        body = self.post_confirm(second, {"allow_duplicate_file": True, "skip_duplicates": False}).json()
        self.assertEqual(body["imported_records"], 3)
        self.assertEqual(Sale.objects.count(), 6)

    def test_confirm_twice_is_409(self):
        batch = self.validated_batch()
        self.assertEqual(self.post_confirm(batch).status_code, 200)
        self.assertEqual(self.post_confirm(batch).status_code, 409)
        self.assertEqual(Sale.objects.count(), 3)

    def test_not_validated_is_409(self):
        batch = self.mapped_batch(VALID_SALES)
        response = self.post_confirm(batch)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Sale.objects.count(), 0)

    def test_data_changed_after_validation(self):
        batch = self.validated_batch()
        self.bread.delete()
        response = self.post_confirm(batch)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["rows"][0]["errors"]["product"][0]["code"], "unknown_product")

    def test_database_error_rolls_back_everything(self):
        batch = self.validated_batch(SALES)
        with mock.patch.object(Sale.objects, "bulk_create", side_effect=IntegrityError):
            response = self.post_confirm(batch, {"create_missing_products": True, "skip_invalid_rows": True})
        self.assertEqual(response.status_code, 409)
        # Новият продукт е създаден преди грешката — и той е върнат.
        self.assertFalse(Product.objects.filter(name="Кифла").exists())
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.VALIDATED)
        self.assertEqual(batch.imported_records, 0)

    def test_missing_file_marks_failed(self):
        batch = self.validated_batch()
        batch.file.storage.delete(batch.file.name)
        self.assertEqual(self.post_confirm(batch).status_code, 409)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.FAILED)
        self.assertTrue(batch.error_message)

    def test_completed_import_cannot_be_deleted_and_records_keep_link(self):
        batch = self.validated_batch()
        self.post_confirm(batch)
        self.assertEqual(self.client.delete(detail_url(self.business.pk, batch.pk)).status_code, 409)
        # При изтриване (напр. от админ панела) данните остават, без връзка към импорта.
        batch.delete()
        self.assertEqual(Sale.objects.filter(import_batch__isnull=True, source=DataSource.IMPORT).count(), 3)

    def test_report_still_available_after_confirm(self):
        batch = self.validated_batch()
        self.post_confirm(batch)
        body = self.client.get(validation_url(self.business.pk, batch.pk)).json()
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["result"]["imported"], 3)


class ConfirmOtherTypesTests(ConfirmAPITestCase):
    def test_expenses(self):
        make_expense(self.business, amount="500.00", expense_date=date(2026, 3, 1), category="rent")
        batch = self.validated_batch(
            "Дата;Сума;Категория;Описание\n01.03.2026;500;наем;\n02.03.2026;120,50;ток;Март\n"
            "03.03.2026;30;Хигиенни;\n04.03.2026;0;наем;\n",
            data_type="expenses",
        )
        body = self.post_confirm(batch).json()
        self.assertEqual(body["result"], {"imported": 2, "rejected": 0, "skipped": 2, "created_products": 0})
        imported = Expense.objects.filter(import_batch=batch).order_by("expense_date")
        self.assertEqual(
            [(e.category, e.amount, e.description, e.source) for e in imported],
            [("utilities", Decimal("120.50"), "Март", "import"), ("other", Decimal("30.00"), "Хигиенни", "import")],
        )

    def test_reviews(self):
        batch = self.validated_batch(
            "Оценка;Дата;Отзив\n5;01.03.2026;Супер\n★★★★☆;02.03.2026;\n",
            data_type="reviews",
        )
        body = self.post_confirm(batch).json()
        self.assertEqual(body["imported_records"], 2)
        reviews = Review.objects.filter(import_batch=batch).order_by("review_date")
        self.assertEqual([(r.rating, r.review_text) for r in reviews], [(5, "Супер"), (4, "")])
        self.assertTrue(all(r.source == DataSource.IMPORT for r in reviews))

    def test_products(self):
        batch = self.validated_batch(
            "Име;Цена;Себестойност;Категория\nКифла;0,80;0,30;Тестени\nхляб;3;;\nПита;1,20;;\n",
            data_type="products",
        )
        body = self.post_confirm(batch).json()
        self.assertEqual(body["result"], {"imported": 2, "rejected": 0, "skipped": 1, "created_products": 0})
        kifla = Product.objects.get(business=self.business, name="Кифла")
        self.assertEqual((kifla.unit_cost, kifla.category, kifla.source), (Decimal("0.30"), "Тестени", "import"))
        # Съществуващият продукт не е презаписан.
        self.bread.refresh_from_db()
        self.assertEqual(self.bread.selling_price, Decimal("2.50"))
        self.assertEqual(self.bread.source, DataSource.MANUAL)

    def test_import_batch_is_exposed_in_resource_api(self):
        batch = self.validated_batch(
            "Име;Цена\nКифла;0,80\n", data_type="products",
        )
        self.post_confirm(batch)
        response = self.client.get(reverse("products:product-list", kwargs={"business_pk": self.business.pk}))
        items = {item["name"]: item for item in response.json()["results"]}
        self.assertEqual((items["Кифла"]["source"], items["Кифла"]["import_batch"]), ("import", batch.pk))
        self.assertEqual((items["Хляб"]["source"], items["Хляб"]["import_batch"]), ("manual", None))


class ConfirmAccessTests(ConfirmAPITestCase):
    def test_viewer_and_stranger(self):
        batch = self.validated_batch()
        self.login(self.viewer)
        self.assertEqual(self.post_confirm(batch).status_code, 403)
        self.login(self.stranger)
        self.assertEqual(self.post_confirm(batch).status_code, 404)
        self.assertEqual(self.post_confirm(batch, business=self.other_business).status_code, 404)
        self.client.logout()
        self.assertEqual(self.post_confirm(batch).status_code, 403)
        self.assertEqual(Sale.objects.count(), 0)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportStatus.VALIDATED)

    def test_import_of_other_business_cannot_write_here(self):
        batch = self.validated_batch()
        ImportBatch.objects.filter(pk=batch.pk).update(business=self.other_business)
        self.assertEqual(self.post_confirm(batch).status_code, 404)

    def test_owner_can_confirm(self):
        batch = self.validated_batch()
        self.login(self.owner)
        self.assertEqual(self.post_confirm(batch).status_code, 200)
