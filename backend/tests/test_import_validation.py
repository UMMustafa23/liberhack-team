"""Валидация на импорта (стъпка 10): валута, категории, правила по вид данни, дубликати, отчет."""
import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.businesses.models import Business
from apps.data_import.models import ImportBatch, ImportStatus
from services.imports.categories import match_expense_category
from services.imports.currency import can_convert, convert, currency_in_cell, parse_currency
from services.imports.file_checks import inspect_upload
from services.imports.validation import ImportOptions, RowStatus, validate_batch
from tests.data_helpers import make_expense, make_product, make_review, make_sale, sofia
from tests.test_import_files import xlsx_bytes

HEADERS = {
    "sales": "product;quantity;sold_at;unit_price;total_amount;currency",
    "expenses": "expense_date;amount;category;description;currency",
    "reviews": "rating;review_date;review_text",
    "products": "name;selling_price;unit_cost;category;description;is_active;currency",
}


def make_batch(business, data_type, rows, header=None, status=ImportStatus.MAPPED, name="data.csv", content=None):
    """ImportBatch с CSV файл; колоните се казват като полетата и се съпоставят едно към едно."""
    header = header or HEADERS[data_type]
    content = content or "\n".join([header, *rows]).encode()
    inspected = inspect_upload(SimpleUploadedFile(name, content))
    columns = inspected.table.columns
    return ImportBatch.objects.create(
        business=business,
        data_type=data_type,
        file=SimpleUploadedFile(name, content),
        file_name=name,
        file_type=inspected.file_type,
        file_size=inspected.file_size,
        sha256=inspected.sha256,
        columns=columns,
        column_mapping={column: column for column in columns},
        row_count=inspected.table.row_count,
        status=status,
    )


def codes(result, row_index, kind="errors"):
    """{поле: [кодове]} за реда с този индекс (0 = първият ред с данни)."""
    issues = getattr(result.rows[row_index], kind)
    return {name: [issue.code for issue in items] for name, items in issues.items()}


def future(days=5) -> str:
    return (timezone.localdate() + timedelta(days=days)).strftime("%d.%m.%Y")


class CurrencyTests(TestCase):
    def test_currency_in_cell(self):
        self.assertEqual(currency_in_cell("12,50 лв."), "BGN")
        self.assertEqual(currency_in_cell("12 лева"), "BGN")
        self.assertEqual(currency_in_cell("€ 3.20"), "EUR")
        self.assertEqual(currency_in_cell("3,20 EUR"), "EUR")
        self.assertEqual(currency_in_cell("$5"), "USD")
        self.assertEqual(currency_in_cell("£5"), "GBP")
        self.assertIsNone(currency_in_cell("12,50"))
        self.assertIsNone(currency_in_cell(12.5))

    def test_parse_currency(self):
        self.assertEqual(parse_currency("лв"), "BGN")
        self.assertEqual(parse_currency(" bgn "), "BGN")
        self.assertEqual(parse_currency("Евро"), "EUR")
        self.assertEqual(parse_currency("eur"), "EUR")
        self.assertEqual(parse_currency("chf"), "CHF")
        self.assertIsNone(parse_currency("12"))
        self.assertIsNone(parse_currency("some text"))

    def test_convert_fixed_rate(self):
        self.assertEqual(convert(Decimal("19.56"), "BGN", "EUR"), Decimal("10.00"))
        self.assertEqual(convert(Decimal("1.95583"), "BGN", "EUR"), Decimal("1.00"))
        self.assertEqual(convert(Decimal("10"), "EUR", "BGN"), Decimal("19.56"))
        self.assertEqual(convert(Decimal("5"), "EUR", "EUR"), Decimal("5"))
        self.assertTrue(can_convert("BGN", "EUR"))
        self.assertFalse(can_convert("USD", "EUR"))
        with self.assertRaises(ValueError):
            convert(Decimal("1"), "USD", "EUR")


class ExpenseCategoryTests(TestCase):
    def test_codes_and_labels(self):
        self.assertEqual(match_expense_category("rent"), "rent")
        self.assertEqual(match_expense_category("RENT"), "rent")
        self.assertEqual(match_expense_category("Taxes and fees"), "taxes")
        self.assertEqual(match_expense_category("Ingredients and materials"), "ingredients")

    def test_bulgarian_synonyms(self):
        cases = {
            "наем": "rent",
            "Заплати": "salaries",
            "заплата за март": "salaries",
            "наем за офиса": "rent",
            "ток и вода": "utilities",
            "Реклама във Facebook": "marketing",
            "куриерска доставка": "delivery",
            "ДДС": "taxes",
            "суровини": "ingredients",
            "оборудване": "equipment",
            "разни": "other",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(match_expense_category(text), expected)

    def test_unknown(self):
        self.assertIsNone(match_expense_category("доставчик"))
        self.assertIsNone(match_expense_category("xyz"))
        self.assertIsNone(match_expense_category("  ...  "))


class ValidationTestCase(TestCase):
    def setUp(self):
        self.enterContext(override_settings(IMPORT_STORAGE_ROOT=self.enterContext(tempfile.TemporaryDirectory())))
        self.business = Business.objects.create(name="Пекарна Слънце", currency="EUR")
        self.other_business = Business.objects.create(name="Кафе Ъгъла", currency="EUR")
        self.bread = make_product(self.business, name="Хляб", price="2.50")

    def validate(self, data_type, rows, options=None, **kwargs):
        batch = make_batch(self.business, data_type, rows, **kwargs)
        return validate_batch(batch, options or ImportOptions())


class SalesValidationTests(ValidationTestCase):
    def test_valid_row(self):
        result = self.validate("sales", ["Хляб;2;01.03.2026 10:30;2,50;;"])
        row = result.rows[0]
        self.assertEqual(row.status, RowStatus.VALID)
        self.assertEqual(row.product, self.bread)
        self.assertEqual(row.values["quantity"], Decimal("2.000"))
        self.assertEqual(row.values["unit_price"], Decimal("2.50"))
        self.assertEqual(row.values["sold_at"], sofia(2026, 3, 1, 10, 30))
        self.assertEqual(row.row, 2)

    def test_product_matched_case_and_space_insensitive(self):
        result = self.validate("sales", ["  хляб  ;1;01.03.2026;;;", "ХЛЯБ;1;02.03.2026;;;"])
        self.assertEqual([r.product for r in result.rows], [self.bread, self.bread])

    def test_product_from_other_business_is_unknown(self):
        make_product(self.other_business, name="Баница")
        result = self.validate("sales", ["Баница;1;01.03.2026;2;;"])
        self.assertEqual(codes(result, 0), {"product": ["unknown_product"]})

    def test_unit_price_defaults_to_product_price(self):
        result = self.validate("sales", ["Хляб;3;01.03.2026;;;"])
        self.assertEqual(result.rows[0].values["unit_price"], Decimal("2.50"))

    def test_unit_price_from_total(self):
        result = self.validate("sales", ["Хляб;4;01.03.2026;;10;", "Хляб;3;02.03.2026;;10;"])
        self.assertEqual(result.rows[0].values["unit_price"], Decimal("2.50"))
        self.assertEqual(result.rows[0].status, RowStatus.VALID)
        self.assertEqual(result.rows[1].values["unit_price"], Decimal("3.33"))
        self.assertEqual(codes(result, 1, "warnings"), {"unit_price": ["rounded"]})

    def test_total_mismatch_is_warning(self):
        result = self.validate("sales", ["Хляб;2;01.03.2026;2,50;6;", "Хляб;2;02.03.2026;2,50;5,01;"])
        self.assertEqual(codes(result, 0, "warnings"), {"total_amount": ["total_mismatch"]})
        self.assertEqual(result.rows[0].warnings["total_amount"][0].as_dict()["expected"], "5.00")
        # Разлика до 1 цент — не е предупреждение.
        self.assertEqual(result.rows[1].status, RowStatus.VALID)

    def test_negative_zero_and_missing_quantity(self):
        result = self.validate("sales", ["Хляб;-1;01.03.2026;;;", "Хляб;0;01.03.2026;;;", "Хляб;;01.03.2026;;;"])
        self.assertEqual(codes(result, 0), {"quantity": ["negative_value"]})
        # Нулата е данни ("нищо не е продадено"), а празната клетка — липса на данни.
        self.assertEqual(result.rows[1].status, RowStatus.ZERO)
        self.assertEqual(codes(result, 2), {"quantity": ["required"]})

    def test_negative_price(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;-2;;"])
        self.assertEqual(codes(result, 0), {"unit_price": ["negative_value"]})

    def test_rounding_warnings(self):
        result = self.validate("sales", ["Хляб;1,23456;01.03.2026;2,555;;"])
        row = result.rows[0]
        self.assertEqual(row.status, RowStatus.WARNING)
        self.assertEqual(row.values["quantity"], Decimal("1.235"))
        self.assertEqual(row.values["unit_price"], Decimal("2.56"))
        self.assertEqual(codes(result, 0, "warnings"), {"quantity": ["rounded"], "unit_price": ["rounded"]})

    def test_out_of_range(self):
        result = self.validate("sales", ["Хляб;1000000000;01.03.2026;;;", "Хляб;1;01.03.2026;99999999999;;"])
        self.assertEqual(codes(result, 0), {"quantity": ["out_of_range"]})
        self.assertEqual(codes(result, 1), {"unit_price": ["out_of_range"]})

    def test_dates(self):
        result = self.validate("sales", [
            f"Хляб;1;{future()};;;", "Хляб;1;31.12.1999;;;", "Хляб;1;вчера;;;",
            f"Хляб;1;{future(1)};;;",
        ])
        self.assertEqual(codes(result, 0), {"sold_at": ["future_date"]})
        self.assertEqual(codes(result, 1), {"sold_at": ["date_too_old"]})
        self.assertEqual(codes(result, 2), {"sold_at": ["invalid_date"]})
        # Утре е допустимо (часови зони, записи предварително).
        self.assertEqual(result.rows[3].status, RowStatus.VALID)

    def test_inactive_product_is_warning(self):
        make_product(self.business, name="Козунак", price="12", is_active=False)
        result = self.validate("sales", ["Козунак;1;01.03.2026;;;"])
        self.assertEqual(codes(result, 0, "warnings"), {"product": ["inactive_product"]})

    def test_unknown_product_is_error_by_default(self):
        result = self.validate("sales", ["Кифла;2;01.03.2026;0,80;;", "кифла;1;02.03.2026;;;", "Пита;1;02.03.2026;;;"])
        self.assertEqual(codes(result, 0), {"product": ["unknown_product"]})
        self.assertEqual(codes(result, 1), {"product": ["unknown_product"]})
        self.assertEqual(
            result.unknown_products,
            [{"name": "Кифла", "rows": 2, "can_create": True}, {"name": "Пита", "rows": 1, "can_create": False}],
        )
        self.assertEqual(result.new_products, {})

    def test_create_missing_products(self):
        options = ImportOptions(create_missing_products=True)
        result = self.validate("sales", ["Кифла;2;01.03.2026;0,80;;", "кифла;1;02.03.2026;;;", "Пита;1;02.03.2026;;;"],
                               options)
        self.assertEqual(codes(result, 0, "warnings"), {"product": ["product_will_be_created"]})
        # Без цена в реда — цената от първия ред с този продукт.
        self.assertEqual(result.rows[1].values["unit_price"], Decimal("0.80"))
        self.assertEqual(result.rows[1].new_product_key, "кифла")
        # Продукт без нито една цена във файла не може да се създаде.
        self.assertEqual(codes(result, 2), {"product": ["unknown_product"]})
        self.assertEqual(result.new_products, {"кифла": {"name": "Кифла", "selling_price": Decimal("0.80")}})

    def test_bgn_in_cell_is_converted(self):
        result = self.validate("sales", ["Хляб;2;01.03.2026;4,89 лв.;9,78 лв.;"])
        row = result.rows[0]
        self.assertEqual(row.values["unit_price"], Decimal("2.50"))
        self.assertEqual(row.values["total_amount"], Decimal("5.00"))
        self.assertEqual(row.converted_from, "BGN")
        self.assertEqual(codes(result, 0, "warnings"), {"currency": ["converted_currency"]})
        self.assertEqual(row.warnings["currency"][0].as_dict()["from"], "BGN")

    def test_currency_column(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;4,89;;BGN", "Хляб;1;02.03.2026;2,50;;EUR"])
        self.assertEqual(result.rows[0].values["unit_price"], Decimal("2.50"))
        self.assertEqual(result.rows[1].status, RowStatus.VALID)

    def test_bgn_business_converts_euro(self):
        Business.objects.filter(pk=self.business.pk).update(currency="BGN")
        self.business.refresh_from_db()
        result = self.validate("sales", ["Хляб;1;01.03.2026;€ 10;;"])
        self.assertEqual(result.rows[0].values["unit_price"], Decimal("19.56"))

    def test_foreign_currency_is_error(self):
        result = self.validate("sales", [
            "Хляб;1;01.03.2026;3;;USD", "Хляб;1;01.03.2026;$3;;", "Хляб;1;01.03.2026;3;;CHF",
        ])
        for index in range(3):
            self.assertEqual(codes(result, index), {"currency": ["currency_mismatch"]})

    def test_currency_conflict_and_invalid(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;3 лв;;EUR", "Хляб;1;01.03.2026;3;;пари"])
        self.assertEqual(codes(result, 0), {"currency": ["currency_conflict"]})
        self.assertEqual(codes(result, 1), {"currency": ["invalid_currency"]})

    def test_duplicate_of_existing_sale(self):
        make_sale(self.bread, quantity="2", unit_price="2.50", sold_at=sofia(2026, 3, 1, 10, 30))
        result = self.validate("sales", ["Хляб;2;01.03.2026 10:30;2,5;;", "Хляб;2;01.03.2026 11:00;2,5;;"])
        self.assertEqual(result.rows[0].status, RowStatus.DUPLICATE)
        self.assertEqual(codes(result, 0, "warnings"), {"non_field_errors": ["duplicate_existing"]})
        self.assertEqual(result.rows[1].status, RowStatus.VALID)
        self.assertEqual(result.importable_rows(), [result.rows[1]])

    def test_duplicate_with_skip_disabled_is_imported(self):
        make_sale(self.bread, quantity="2", unit_price="2.50", sold_at=sofia(2026, 3, 1))
        result = self.validate("sales", ["Хляб;2;01.03.2026;2,50;;"], ImportOptions(skip_duplicates=False))
        self.assertEqual(result.importable_rows(), result.rows)

    def test_duplicate_in_other_business_is_ignored(self):
        other_bread = make_product(self.other_business, name="Хляб", price="2.50")
        make_sale(other_bread, quantity="2", unit_price="2.50", sold_at=sofia(2026, 3, 1))
        result = self.validate("sales", ["Хляб;2;01.03.2026;2,50;;"])
        self.assertEqual(result.rows[0].status, RowStatus.VALID)

    def test_duplicate_in_file_is_only_warning(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;", "хляб;1;01.03.2026;2,50;;"])
        self.assertEqual(result.rows[0].status, RowStatus.VALID)
        self.assertEqual(codes(result, 1, "warnings"), {"non_field_errors": ["duplicate_in_file"]})
        self.assertEqual(result.rows[1].warnings["non_field_errors"][0].as_dict()["first_row"], 2)
        self.assertEqual(len(result.importable_rows()), 2)

    def test_sales_gap(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;", "Хляб;1;02.03.2026;;;", "Хляб;1;06.03.2026;;;"])
        gap = next(w for w in result.file_warnings if w["code"] == "sales_gap")
        self.assertEqual(gap["gaps"], [{"start": "2026-03-03", "end": "2026-03-05", "days": 3}])
        self.assertFalse(gap["gaps_truncated"])

    def test_zero_rows_are_not_gaps(self):
        # 03.03 и 05.03 липсват (по 1 ден — под прага), 04.03 е изрична нула.
        result = self.validate("sales", [
            "Хляб;1;01.03.2026;;;", "Хляб;1;02.03.2026;;;", "Хляб;0;04.03.2026;;;", "Хляб;1;06.03.2026;;;",
        ])
        self.assertFalse([w for w in result.file_warnings if w["code"] == "sales_gap"])

    @override_settings(IMPORT_SALES_GAP_MIN_DAYS=1)
    def test_gap_threshold_from_settings(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;", "Хляб;1;03.03.2026;;;"])
        gap = next(w for w in result.file_warnings if w["code"] == "sales_gap")
        self.assertEqual(gap["gaps"], [{"start": "2026-03-02", "end": "2026-03-02", "days": 1}])


class ExpensesValidationTests(ValidationTestCase):
    def test_categories(self):
        result = self.validate("expenses", [
            "01.03.2026;500;Наем;;", "01.03.2026;120,50;ток;Март;", "01.03.2026;30;Хигиенни;;",
            "01.03.2026;40;Хигиенни;Препарати;", "01.03.2026;10;;;",
        ])
        values = [r.values for r in result.rows]
        self.assertEqual([v["category"] for v in values], ["rent", "utilities", "other", "other", "other"])
        self.assertEqual(values[1]["description"], "Март")
        # Непознатата категория се пази в описанието, ако то е празно.
        self.assertEqual(values[2]["description"], "Хигиенни")
        self.assertEqual(values[3]["description"], "Препарати")
        self.assertEqual(codes(result, 2, "warnings"), {"category": ["unknown_category"]})
        self.assertEqual(result.rows[4].status, RowStatus.VALID)

    def test_amounts(self):
        result = self.validate("expenses", ["01.03.2026;-5;наем;;", "01.03.2026;0;наем;;", "01.03.2026;;наем;;",
                                            "01.03.2026;195,583 лв;наем;;"])
        self.assertEqual(codes(result, 0), {"amount": ["negative_value"]})
        self.assertEqual(result.rows[1].status, RowStatus.ZERO)
        self.assertEqual(codes(result, 2), {"amount": ["required"]})
        self.assertEqual(result.rows[3].values["amount"], Decimal("100.00"))

    def test_duplicate_of_existing_expense(self):
        make_expense(self.business, amount="500.00", expense_date=date(2026, 3, 1), category="rent",
                     description="Наем  МАРТ")
        result = self.validate("expenses", ["01.03.2026;500;наем;наем март;", "01.03.2026;500;наем;;"])
        self.assertEqual(result.rows[0].status, RowStatus.DUPLICATE)
        self.assertEqual(result.rows[1].status, RowStatus.VALID)

    def test_date_rules(self):
        result = self.validate("expenses", [f"{future()};10;наем;;", "01.01.1990;10;наем;;"])
        self.assertEqual(codes(result, 0), {"expense_date": ["future_date"]})
        self.assertEqual(codes(result, 1), {"expense_date": ["date_too_old"]})


class ReviewsValidationTests(ValidationTestCase):
    def test_rating_range(self):
        result = self.validate("reviews", ["5;01.03.2026;Супер", "6;01.03.2026;", "0;01.03.2026;", "★★★★☆;01.03.2026;",
                                           "4,5;01.03.2026;"])
        self.assertEqual(result.rows[0].status, RowStatus.VALID)
        self.assertEqual(codes(result, 1), {"rating": ["out_of_range"]})
        self.assertEqual(codes(result, 2), {"rating": ["out_of_range"]})
        self.assertEqual(result.rows[3].values["rating"], 4)
        self.assertEqual(codes(result, 4), {"rating": ["invalid_integer"]})

    def test_duplicate_of_existing_review(self):
        make_review(self.business, rating=5, review_date=date(2026, 3, 1), review_text="Много вкусно!")
        result = self.validate("reviews", ["5;01.03.2026;много вкусно!", "4;01.03.2026;много вкусно!"])
        self.assertEqual(result.rows[0].status, RowStatus.DUPLICATE)
        self.assertEqual(result.rows[1].status, RowStatus.VALID)


class ProductsValidationTests(ValidationTestCase):
    def test_valid_and_defaults(self):
        result = self.validate("products", ["Кифла;0,80;0,30;Тестени;;;", "Мостра;0;;;;не;"])
        self.assertEqual(result.rows[0].status, RowStatus.VALID)
        self.assertTrue(result.rows[0].values["is_active"])
        # Цена 0 е позволена при продуктите.
        self.assertEqual(result.rows[1].status, RowStatus.VALID)
        self.assertFalse(result.rows[1].values["is_active"])
        self.assertIsNone(result.rows[1].values["unit_cost"])

    def test_negative_and_missing_price(self):
        result = self.validate("products", ["Кифла;-1;;;;;", "Пита;;;;;;", "Баница;2;-1;;;;"])
        self.assertEqual(codes(result, 0), {"selling_price": ["negative_value"]})
        self.assertEqual(codes(result, 1), {"selling_price": ["required"]})
        self.assertEqual(codes(result, 2), {"unit_cost": ["negative_value"]})

    def test_existing_product_is_skipped(self):
        result = self.validate("products", [" хляб ;3;;;;;"], ImportOptions(skip_duplicates=False))
        self.assertEqual(result.rows[0].status, RowStatus.DUPLICATE)
        self.assertEqual(codes(result, 0, "warnings"), {"name": ["product_exists"]})
        # Съществуващ продукт не се презаписва, дори без skip_duplicates.
        self.assertEqual(result.importable_rows(), [])

    def test_duplicate_name_in_file_is_error(self):
        result = self.validate("products", ["Кифла;0,80;;;;;", "КИФЛА;0,90;;;;;"])
        self.assertEqual(result.rows[0].status, RowStatus.VALID)
        self.assertEqual(codes(result, 1), {"name": ["duplicate_in_file"]})

    def test_name_whitespace_is_collapsed(self):
        result = self.validate("products", ["  Козунак   с   орехи ;12;;;;;"])
        self.assertEqual(result.rows[0].values["name"], "Козунак с орехи")


class SummaryAndBlockingTests(ValidationTestCase):
    def test_summary_counts(self):
        make_sale(self.bread, quantity="1", unit_price="2.50", sold_at=sofia(2026, 3, 1))
        result = self.validate("sales", [
            "Хляб;1;01.03.2026;;;",      # duplicate
            "Хляб;2;01.03.2026;;;",      # valid
            "Хляб;2;01.03.2026;2,555;;",  # warning
            "Хляб;0;02.03.2026;;;",      # zero
            "Кифла;1;02.03.2026;1;;",    # error
        ])
        summary = result.summary()
        self.assertEqual(
            {k: summary[k] for k in ("total_rows", "valid_rows", "warning_rows", "error_rows", "zero_rows",
                                    "duplicate_rows", "will_import", "will_reject", "will_skip")},
            {"total_rows": 5, "valid_rows": 1, "warning_rows": 1, "error_rows": 1, "zero_rows": 1,
             "duplicate_rows": 1, "will_import": 2, "will_reject": 1, "will_skip": 2},
        )
        self.assertFalse(summary["can_confirm"])
        self.assertEqual(summary["blocking"], ["has_errors"])

    def test_skip_invalid_rows_unblocks(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;", "Хляб;-1;01.03.2026;;;"],
                               ImportOptions(skip_invalid_rows=True))
        self.assertTrue(result.summary()["can_confirm"])

    def test_nothing_to_import(self):
        result = self.validate("sales", ["Хляб;0;01.03.2026;;;"])
        self.assertEqual(result.blocking(), ["nothing_to_import"])

    def test_duplicate_file(self):
        first = make_batch(self.business, "sales", ["Хляб;1;01.03.2026;;;"], status=ImportStatus.COMPLETED)
        ImportBatch.objects.filter(pk=first.pk).update(completed_at=timezone.now())
        # Същият файл в друг бизнес не е дубликат.
        make_batch(self.other_business, "sales", ["Хляб;1;01.03.2026;;;"], status=ImportStatus.COMPLETED)
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;"])
        warning = result.duplicate_file
        self.assertEqual(warning["import_id"], first.pk)
        self.assertEqual(result.blocking(), ["duplicate_file"])
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;"], ImportOptions(allow_duplicate_file=True))
        self.assertEqual(result.blocking(), [])

    def test_unfinished_batch_with_same_file_is_not_duplicate(self):
        make_batch(self.business, "sales", ["Хляб;1;01.03.2026;;;"], status=ImportStatus.VALIDATED)
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;"])
        self.assertIsNone(result.duplicate_file)

    def test_report_lists_only_flagged_rows(self):
        result = self.validate("sales", ["Хляб;1;01.03.2026;;;", "Хляб;-1;02.03.2026;;;"])
        report = result.report()
        self.assertEqual([r["row"] for r in report["rows"]], [3])
        self.assertEqual(report["rows"][0]["status"], "error")
        self.assertEqual(report["rows"][0]["errors"]["quantity"][0]["code"], "negative_value")
        self.assertTrue(report["rows"][0]["errors"]["quantity"][0]["message"])
        self.assertFalse(report["rows_truncated"])
        self.assertEqual(report["unknown_products"], [])
        self.assertEqual(report["options"]["skip_duplicates"], True)

    def test_report_is_truncated(self):
        result = self.validate("sales", [f"Хляб;-1;0{d}.03.2026;;;" for d in range(1, 6)])
        report = result.report(max_rows=2)
        self.assertEqual(len(report["rows"]), 2)
        self.assertTrue(report["rows_truncated"])
        self.assertEqual(report["summary"]["error_rows"], 5)

    def test_report_without_unknown_products_for_other_types(self):
        result = self.validate("reviews", ["5;01.03.2026;"])
        self.assertNotIn("unknown_products", result.report())

    def test_mapped_by_column_names(self):
        # Колоните не трябва да се казват като полетата — важно е съпоставянето.
        batch = make_batch(self.business, "sales", ["01.03.2026;Хляб;3"], header="Дата;Артикул;Бр.")
        batch.column_mapping = {"sold_at": "Дата", "product": "Артикул", "quantity": "Бр."}
        batch.save()
        result = validate_batch(batch)
        self.assertEqual(result.rows[0].status, RowStatus.VALID)
        self.assertEqual(result.rows[0].values["quantity"], Decimal("3.000"))

    def test_xlsx_native_values(self):
        content = xlsx_bytes([
            ["product", "quantity", "sold_at", "unit_price"],
            ["Хляб", 2, datetime(2026, 3, 1, 10, 30), 2.5],
            ["Хляб", 1.5, date(2026, 3, 2), None],
        ])
        batch = make_batch(self.business, "sales", [], name="data.xlsx", content=content)
        result = validate_batch(batch)
        self.assertEqual([r.status for r in result.rows], [RowStatus.VALID, RowStatus.VALID])
        self.assertEqual(result.rows[0].values["sold_at"], sofia(2026, 3, 1, 10, 30))
        self.assertEqual(result.rows[1].values["quantity"], Decimal("1.500"))
        self.assertEqual(result.rows[1].values["unit_price"], Decimal("2.50"))
