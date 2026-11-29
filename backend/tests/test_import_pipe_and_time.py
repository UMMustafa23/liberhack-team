"""CSV с разделител „|“ и отделна колона за час (напр. transaction_date + transaction_time)."""
import io
from datetime import time
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse

from apps.sales.models import Sale
from services.imports.coercion import coerce_value, parse_time
from services.imports.fields import get_fields
from services.imports.file_checks import ImportLimits
from services.imports.mapping import detect_mapping
from services.imports.readers import detect_delimiter, read_table
from tests.data_helpers import make_product, sofia
from tests.test_imports_api import ImportAPITestCase

HEADER = (
    "transaction_id|transaction_date|transaction_time|transaction_qty|store_id|store_location|"
    "product_id|unit_price|product_category|product_type|product_detail"
)
COFFEE_CSV = (
    f"{HEADER}\n"
    "1|01.03.2026|7:06:11|2|5|Lower Manhattan|32|3.0|Coffee|Gourmet brewed coffee|Ethiopia Rg\n"
    "2|01.03.2026|07:08:56|1|5|Lower Manhattan|57|3.1|Tea|Brewed Chai tea|Spicy Eye Opener Chai Lg\n"
    "3|2026-03-02|18:30|1|8|Hell's Kitchen|32|3.0|Coffee|Gourmet brewed coffee|Ethiopia Rg\n"
)
COLUMNS = HEADER.split("|")


class PipeDelimiterTests(SimpleTestCase):
    def test_pipe_is_detected(self):
        self.assertEqual(detect_delimiter(COFFEE_CSV), "|")
        self.assertEqual(detect_delimiter("a;b;c\n1;2;3\n"), ";")

    def test_pipe_csv_is_read_into_columns(self):
        table = read_table(io.BytesIO(COFFEE_CSV.encode()), "csv", ImportLimits.from_settings())
        self.assertEqual(table.columns, COLUMNS)
        self.assertEqual(table.row_count, 3)
        self.assertEqual(table.sample_rows[0][-1], "Ethiopia Rg")


class CoffeeShopMappingTests(SimpleTestCase):
    def test_columns_are_detected(self):
        mapping = detect_mapping("sales", COLUMNS)
        self.assertEqual(mapping["product"], "product_detail")
        self.assertEqual(mapping["quantity"], "transaction_qty")
        self.assertEqual(mapping["sold_at"], "transaction_date")
        self.assertEqual(mapping["sold_time"], "transaction_time")
        self.assertEqual(mapping["unit_price"], "unit_price")
        self.assertIsNone(mapping["total_amount"])

    def test_time_is_optional(self):
        sold_time = next(f for f in get_fields("sales") if f.name == "sold_time")
        self.assertFalse(sold_time.required)
        self.assertEqual(coerce_value("", sold_time), (None, None))


class ParseTimeTests(SimpleTestCase):
    def test_valid(self):
        for raw, expected in (
            ("7:06", time(7, 6)),
            ("07:06:11", time(7, 6, 11)),
            ("7:06:11.500", time(7, 6, 11)),
            ("18.30", time(18, 30)),
            ("9:15 ч.", time(9, 15)),
            ("7:06 PM", time(19, 6)),
            ("12:00 am", time(0, 0)),
            (time(8, 30, 15, 999), time(8, 30, 15)),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(parse_time(raw), expected)

    def test_invalid(self):
        for raw in ("25:00", "7:61", "13:00 pm", "вчера", "7", 715, None):
            with self.subTest(raw=raw):
                self.assertIsNone(parse_time(raw))

    def test_error_code(self):
        field = next(f for f in get_fields("sales") if f.name == "sold_time")
        self.assertEqual(coerce_value("25:99", field)[1].code, "invalid_time")


class CoffeeShopImportAPITests(ImportAPITestCase):
    def test_import_merges_date_and_time(self):
        make_product(self.business, name="Ethiopia Rg", price="3.00", cost="1.00")
        make_product(self.business, name="Spicy Eye Opener Chai Lg", price="3.10", cost="1.20")
        self.login(self.editor)

        response = self.post_file(file=SimpleUploadedFile("coffee.csv", COFFEE_CSV.encode(), "text/csv"))
        self.assertEqual(response.status_code, 201, response.content)
        batch = response.json()
        self.assertEqual(batch["column_mapping"]["sold_time"], "transaction_time")
        pk = batch["id"]
        kwargs = {"business_pk": self.business.pk, "pk": pk}

        # Предложението се потвърждава както е.
        put = self.client.put(reverse("imports:import-mapping", kwargs=kwargs),
                              {"mapping": batch["column_mapping"]}, format="json")
        self.assertEqual(put.status_code, 200, put.content)

        preview = self.client.get(reverse("imports:import-preview", kwargs=kwargs)).json()
        first = preview["rows"][0]["values"]
        self.assertEqual(first["sold_time"], "07:06:11")
        self.assertEqual(first["sold_at"], "2026-03-01T07:06:11+02:00")

        report = self.client.post(reverse("imports:import-validate", kwargs=kwargs), {}, format="json")
        self.assertEqual(report.status_code, 200, report.content)
        self.assertEqual(report.json()["summary"]["blocking"], [])

        confirm = self.client.post(reverse("imports:import-confirm", kwargs=kwargs), {}, format="json")
        self.assertEqual(confirm.status_code, 200, confirm.content)
        self.assertEqual(confirm.json()["imported_records"], 3)

        sales = list(Sale.objects.filter(business=self.business).order_by("sold_at"))
        self.assertEqual([s.sold_at for s in sales], [
            sofia(2026, 3, 1, 7, 6, 11), sofia(2026, 3, 1, 7, 8, 56), sofia(2026, 3, 2, 18, 30),
        ])
        self.assertEqual(sales[0].total_amount, Decimal("6.00"))

    def test_invalid_time_is_reported(self):
        make_product(self.business, name="Ethiopia Rg", price="3.00")
        self.login(self.editor)
        content = f"{HEADER}\n1|01.03.2026|25:61|1|5|X|32|3.0|Coffee|Brewed|Ethiopia Rg\n"
        batch = self.post_file(file=SimpleUploadedFile("bad.csv", content.encode(), "text/csv")).json()
        kwargs = {"business_pk": self.business.pk, "pk": batch["id"]}
        self.client.put(reverse("imports:import-mapping", kwargs=kwargs), {"mapping": batch["column_mapping"]}, format="json")
        body = self.client.post(reverse("imports:import-validate", kwargs=kwargs), {}, format="json").json()
        self.assertIn("invalid_time", str(body))
