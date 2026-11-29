"""Съпоставяне на колони, привеждане на стойности и preview (services/imports) — без база данни."""
import io
import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from services.imports.coercion import (
    coerce_value,
    parse_boolean,
    parse_date,
    parse_datetime,
    parse_decimal,
    parse_integer,
    to_json,
)
from services.imports.fields import FIELDS_BY_DATA_TYPE, get_fields
from services.imports.mapping import (
    clean_mapping,
    detect_mapping,
    mapping_errors,
    missing_required,
    normalize_header,
    unmapped_columns,
)
from services.imports.preview import preview_rows
from tests.test_import_files import xlsx_bytes

SOFIA = ZoneInfo("Europe/Sofia")


def field(data_type, name):
    return next(f for f in get_fields(data_type) if f.name == name)


class NormalizeHeaderTests(SimpleTestCase):
    def test_case_spaces_and_punctuation(self):
        self.assertEqual(normalize_header("  Дата   на\tПродажба "), "дата на продажба")
        self.assertEqual(normalize_header("unit_price"), "unit price")
        self.assertEqual(normalize_header("Ед. цена"), "ед цена")
        self.assertEqual(normalize_header("Sale-Date"), "sale date")
        self.assertEqual(normalize_header("﻿Product"), "product")

    def test_brackets_and_units_are_removed(self):
        self.assertEqual(normalize_header("Цена (лв.)"), "цена")
        self.assertEqual(normalize_header("Amount [EUR]"), "amount")
        self.assertEqual(normalize_header("Обща сума, лв"), "обща сума")
        self.assertEqual(normalize_header("Price €"), "price")

    def test_unit_word_alone_is_kept(self):
        # "Бр." само по себе си е синоним на количество.
        self.assertEqual(normalize_header("Бр."), "бр")


class FieldSchemaTests(SimpleTestCase):
    def test_every_data_type_has_required_fields(self):
        for data_type, fields in FIELDS_BY_DATA_TYPE.items():
            with self.subTest(data_type=data_type):
                self.assertTrue(any(f.required for f in fields))
                names = [f.name for f in fields]
                self.assertEqual(len(names), len(set(names)))

    def test_synonyms_are_normalized_english_or_bulgarian(self):
        # Синонимите са само на английски и български (българската азбука, без други кирилски букви).
        allowed = re.compile(r"[a-z0-9 а-ъьюяѝ]+")
        for data_type, fields in FIELDS_BY_DATA_TYPE.items():
            for target in fields:
                for synonym in target.synonyms:
                    with self.subTest(data_type=data_type, synonym=synonym):
                        self.assertEqual(normalize_header(synonym), synonym)
                        self.assertTrue(allowed.fullmatch(synonym))


class DetectMappingTests(SimpleTestCase):
    def test_sales_bulgarian(self):
        mapping = detect_mapping("sales", ["Дата", "Продукт", "Количество", "Цена"])
        self.assertEqual(
            mapping,
            {"product": "Продукт", "quantity": "Количество", "sold_at": "Дата", "sold_time": None,
             "unit_price": "Цена", "total_amount": None, "currency": None},
        )

    def test_sales_english(self):
        mapping = detect_mapping("sales", ["Date", "Item", "Qty", "Price (EUR)", "Total"])
        self.assertEqual(
            mapping,
            {"product": "Item", "quantity": "Qty", "sold_at": "Date", "sold_time": None,
             "unit_price": "Price (EUR)", "total_amount": "Total", "currency": None},
        )

    def test_sales_bulgarian_variants(self):
        columns = ["Ед. цена", "Артикул", "Бр.", "Дата на продажба", "Обща сума, лв", "Бележка"]
        mapping = detect_mapping("sales", columns)
        self.assertEqual(mapping["product"], "Артикул")
        self.assertEqual(mapping["quantity"], "Бр.")
        self.assertEqual(mapping["sold_at"], "Дата на продажба")
        self.assertEqual(mapping["unit_price"], "Ед. цена")
        self.assertEqual(mapping["total_amount"], "Обща сума, лв")

    def test_case_insensitive(self):
        mapping = detect_mapping("sales", ["PRODUCT", "quantity", "DaTe"])
        self.assertEqual((mapping["product"], mapping["quantity"], mapping["sold_at"]),
                         ("PRODUCT", "quantity", "DaTe"))

    def test_field_name_itself_is_recognized(self):
        mapping = detect_mapping("sales", ["product", "quantity", "sold_at", "unit_price"])
        self.assertEqual(mapping["sold_at"], "sold_at")
        self.assertEqual(mapping["unit_price"], "unit_price")

    def test_typos_are_matched_fuzzily(self):
        mapping = detect_mapping("sales", ["Quantiy", "Prodcut name", "Колчество на продажба"])
        self.assertEqual(mapping["quantity"], "Quantiy")
        self.assertEqual(mapping["product"], "Prodcut name")

    def test_short_headers_are_not_fuzzy(self):
        mapping = detect_mapping("sales", ["Бф", "Qtx"])
        self.assertEqual(mapping["quantity"], None)

    def test_unknown_columns_stay_unmapped(self):
        mapping = detect_mapping("sales", ["Склад", "Касиер"])
        self.assertTrue(all(value is None for value in mapping.values()))

    def test_one_column_goes_to_one_field(self):
        # "Сума" е синоним и на total_amount, но "Цена" е по-точна за unit_price — няма двойно ползване.
        mapping = detect_mapping("sales", ["Продукт", "Сума"])
        self.assertEqual(mapping["total_amount"], "Сума")
        self.assertEqual(mapping["unit_price"], None)
        self.assertEqual(list(mapping.values()).count("Сума"), 1)

    def test_exact_match_beats_fuzzy(self):
        mapping = detect_mapping("sales", ["Quantiy", "Quantity"])
        self.assertEqual(mapping["quantity"], "Quantity")

    def test_date_depends_on_data_type(self):
        self.assertEqual(detect_mapping("expenses", ["Дата", "Сума"])["expense_date"], "Дата")
        self.assertEqual(detect_mapping("reviews", ["Дата", "Оценка"])["review_date"], "Дата")

    def test_expenses(self):
        mapping = detect_mapping("expenses", ["Дата", "Сума", "Категория", "Описание"])
        self.assertEqual(
            mapping,
            {"expense_date": "Дата", "amount": "Сума", "category": "Категория", "description": "Описание",
             "currency": None},
        )

    def test_reviews(self):
        mapping = detect_mapping("reviews", ["Score", "Posted on", "Feedback"])
        self.assertEqual(mapping, {"rating": "Score", "review_date": "Posted on", "review_text": "Feedback"})

    def test_products(self):
        mapping = detect_mapping("products", ["Наименование", "Продажна цена", "Себестойност", "Активен"])
        self.assertEqual(mapping["name"], "Наименование")
        self.assertEqual(mapping["selling_price"], "Продажна цена")
        self.assertEqual(mapping["unit_cost"], "Себестойност")
        self.assertEqual(mapping["is_active"], "Активен")
        self.assertEqual(mapping["category"], None)

    def test_result_has_key_for_every_field(self):
        for data_type in FIELDS_BY_DATA_TYPE:
            with self.subTest(data_type=data_type):
                self.assertEqual(
                    list(detect_mapping(data_type, [])), [f.name for f in get_fields(data_type)]
                )


class MappingValidationTests(SimpleTestCase):
    columns = ["Дата", "Продукт", "Брой", "Цена"]

    def valid(self, **override):
        mapping = {"product": "Продукт", "quantity": "Брой", "sold_at": "Дата"}
        mapping.update(override)
        return mapping

    def test_valid_mapping(self):
        self.assertEqual(mapping_errors("sales", self.columns, self.valid()), {})
        self.assertEqual(mapping_errors("sales", self.columns, self.valid(unit_price="Цена")), {})

    def test_required_field_missing(self):
        errors = mapping_errors("sales", self.columns, self.valid(quantity=None))
        self.assertEqual(list(errors), ["quantity"])
        errors = mapping_errors("sales", self.columns, {"product": "Продукт", "sold_at": ""})
        self.assertEqual(set(errors), {"quantity", "sold_at"})

    def test_unknown_column(self):
        errors = mapping_errors("sales", self.columns, self.valid(unit_price="Price"))
        self.assertIn("unit_price", errors)

    def test_column_names_are_exact(self):
        errors = mapping_errors("sales", self.columns, self.valid(product="продукт"))
        self.assertIn("product", errors)

    def test_column_used_twice(self):
        errors = mapping_errors("sales", self.columns, self.valid(unit_price="Брой"))
        self.assertEqual(list(errors), ["unit_price"])

    def test_unknown_field(self):
        errors = mapping_errors("sales", self.columns, self.valid(discount="Цена"))
        self.assertIn("discount", str(errors["non_field_errors"][0]))

    def test_non_string_column(self):
        errors = mapping_errors("sales", self.columns, self.valid(unit_price=3))
        self.assertIn("unit_price", errors)

    def test_not_a_dict(self):
        self.assertIn("non_field_errors", mapping_errors("sales", self.columns, ["Дата"]))

    def test_clean_mapping_fills_all_fields(self):
        self.assertEqual(
            clean_mapping("sales", self.valid(unit_price="")),
            {"product": "Продукт", "quantity": "Брой", "sold_at": "Дата", "sold_time": None,
             "unit_price": None, "total_amount": None, "currency": None},
        )

    def test_helpers(self):
        mapping = clean_mapping("sales", {"product": "Продукт"})
        self.assertEqual(missing_required("sales", mapping), ["quantity", "sold_at"])
        self.assertEqual(unmapped_columns(self.columns, mapping), ["Дата", "Брой", "Цена"])


class ParseDecimalTests(SimpleTestCase):
    def test_formats(self):
        cases = {
            "12": "12", "12.5": "12.5", "12,5": "12.5", "1 234,50": "1234.50",
            "1 234,50": "1234.50", "1,234.50": "1234.50", "1.234,50": "1234.50",
            "1.234.567": "1234567", "1,234,567.89": "1234567.89", "1'234.5": "1234.5",
            "12,50 лв.": "12.50", "12.50лв": "12.50", "€ 3.20": "3.20", "3.20 EUR": "3.20",
            "5 бр": "5", "-5": "-5", "+2.5": "2.5",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(parse_decimal(raw), Decimal(expected))

    def test_single_comma_is_decimal_separator(self):
        self.assertEqual(parse_decimal("1,234"), Decimal("1.234"))

    def test_invalid(self):
        for raw in ("abc", "1,2,3", "12,34.5", "1.2.3", "", "1e5", "NaN", "Infinity", "--1", "12-5"):
            with self.subTest(raw=raw):
                self.assertIsNone(parse_decimal(raw))

    def test_native_numbers_from_xlsx(self):
        self.assertEqual(parse_decimal(3), Decimal(3))
        self.assertEqual(parse_decimal(120.5), Decimal("120.5"))
        self.assertEqual(parse_decimal(0.1), Decimal("0.1"))
        self.assertIsNone(parse_decimal(float("nan")))
        self.assertIsNone(parse_decimal(True))
        self.assertIsNone(parse_decimal(date(2026, 3, 1)))


class ParseIntegerTests(SimpleTestCase):
    def test_values(self):
        self.assertEqual(parse_integer("4"), 4)
        self.assertEqual(parse_integer("4.0"), 4)
        self.assertEqual(parse_integer(5.0), 5)
        self.assertEqual(parse_integer("★★★★☆"), 4)
        self.assertIsNone(parse_integer("4.5"))
        self.assertIsNone(parse_integer("отлично"))


class ParseDateTests(SimpleTestCase):
    def test_formats(self):
        expected = date(2026, 3, 1)
        for raw in ("2026-03-01", "01.03.2026", "1.3.2026", "01/03/2026", "01-03-2026",
                    "01.03.26", "01.03.2026 г.", "01.03.2026г", "2026-03-01T10:30:00", "01.03.2026 14:05"):
            with self.subTest(raw=raw):
                self.assertEqual(parse_date(raw), expected)

    def test_day_month_order_only(self):
        # 03/31/2026 (американски формат) не се приема.
        self.assertIsNone(parse_date("03/31/2026"))
        self.assertEqual(parse_date("03/04/2026"), date(2026, 4, 3))

    def test_invalid(self):
        for raw in ("31.02.2026", "вчера", "2026-13-01", "45000", 45000, "14:05"):
            with self.subTest(raw=raw):
                self.assertIsNone(parse_date(raw))

    def test_native_values_from_xlsx(self):
        self.assertEqual(parse_date(datetime(2026, 3, 1, 23, 30)), date(2026, 3, 1))
        self.assertEqual(parse_date(date(2026, 3, 1)), date(2026, 3, 1))

    def test_aware_datetime_uses_local_date(self):
        # 22:30 UTC на 1 март е вече 2 март в София.
        self.assertEqual(parse_date("2026-03-01T22:30:00+00:00"), date(2026, 3, 2))


class ParseDatetimeTests(SimpleTestCase):
    def test_naive_is_local_time(self):
        self.assertEqual(parse_datetime("01.03.2026 14:05"), datetime(2026, 3, 1, 14, 5, tzinfo=SOFIA))
        self.assertEqual(parse_datetime("2026-07-01"), datetime(2026, 7, 1, tzinfo=SOFIA))
        self.assertEqual(parse_datetime(datetime(2026, 3, 1, 9, 0)), datetime(2026, 3, 1, 9, 0, tzinfo=SOFIA))

    def test_offset_is_kept(self):
        parsed = parse_datetime("2026-03-01T10:30:00+00:00")
        self.assertEqual(parsed.utcoffset().total_seconds(), 0)
        self.assertEqual(to_json(parsed), "2026-03-01T12:30:00+02:00")


class ParseBooleanTests(SimpleTestCase):
    def test_values(self):
        for raw in ("да", "Да", "yes", "TRUE", "1", "активен", "x", True, 1):
            with self.subTest(raw=raw):
                self.assertIs(parse_boolean(raw), True)
        for raw in ("не", "no", "false", "0", "неактивен", False, 0):
            with self.subTest(raw=raw):
                self.assertIs(parse_boolean(raw), False)
        self.assertIsNone(parse_boolean("може би"))
        self.assertIsNone(parse_boolean(2))


class CoerceValueTests(SimpleTestCase):
    def test_blank_values(self):
        self.assertEqual(coerce_value("  ", field("sales", "unit_price")), (None, None))
        value, error = coerce_value(None, field("sales", "quantity"))
        self.assertIsNone(value)
        self.assertEqual(error.code, "required")

    def test_text_is_trimmed(self):
        self.assertEqual(coerce_value("  Хляб  ", field("sales", "product")), ("Хляб", None))
        self.assertEqual(coerce_value(12.0, field("sales", "product")), ("12", None))

    def test_text_too_long(self):
        value, error = coerce_value("х" * 201, field("sales", "product"))
        self.assertIsNone(value)
        self.assertEqual(error.code, "too_long")

    def test_error_codes(self):
        self.assertEqual(coerce_value("abc", field("sales", "quantity"))[1].code, "invalid_number")
        self.assertEqual(coerce_value("4.5", field("reviews", "rating"))[1].code, "invalid_integer")
        self.assertEqual(coerce_value("вчера", field("sales", "sold_at"))[1].code, "invalid_date")
        self.assertEqual(coerce_value("може би", field("products", "is_active"))[1].code, "invalid_boolean")

    def test_error_as_dict(self):
        error = coerce_value("abc", field("sales", "quantity"))[1]
        self.assertEqual(error.as_dict(), {"code": "invalid_number", "message": "Not a valid number."})

    def test_range_is_not_checked_here(self):
        # Отрицателни суми и оценка 7 се хващат в стъпка 10.
        self.assertEqual(coerce_value("-5", field("expenses", "amount")), (Decimal("-5"), None))
        self.assertEqual(coerce_value("7", field("reviews", "rating")), (7, None))

    def test_to_json(self):
        self.assertEqual(to_json(Decimal("2.50")), "2.50")
        self.assertEqual(to_json(date(2026, 3, 1)), "2026-03-01")
        self.assertIsNone(to_json(None))


class PreviewRowsTests(SimpleTestCase):
    mapping = {"product": "Продукт", "quantity": "Брой", "sold_at": "Дата", "sold_time": None,
               "unit_price": "Цена", "total_amount": None, "currency": None}
    columns = ["Дата", "Продукт", "Брой", "Цена"]

    def test_csv(self):
        text = (
            "Дата;Продукт;Брой;Цена\n"
            "01.03.2026;Хляб;2;2,50\n"
            "\n"
            "вчера;Кифла;много;\n"
            "02.03.2026;Баница;1\n"
        )
        rows = preview_rows(io.BytesIO(text.encode()), "csv", "sales", self.columns, self.mapping)
        self.assertEqual(len(rows), 3)
        first = rows[0].as_dict()
        self.assertEqual(first["row"], 2)
        self.assertEqual(
            first["values"],
            {"product": "Хляб", "quantity": "2", "sold_at": "2026-03-01T00:00:00+02:00", "sold_time": None,
             "unit_price": "2.50", "total_amount": None, "currency": None},
        )
        self.assertEqual(first["errors"], {})

        # Празният ред се пропуска, но номерацията следва файла.
        second = rows[1]
        self.assertEqual(second.row, 4)
        self.assertEqual(set(second.errors), {"sold_at", "quantity"})
        self.assertIsNone(second.values["unit_price"])

        # По-къс ред: липсващата клетка е празна.
        self.assertEqual(rows[2].values["unit_price"], None)
        self.assertEqual(rows[2].errors, {})

    def test_limit(self):
        lines = ["Дата,Продукт,Брой"] + [f"01.03.2026,Хляб,{n}" for n in range(1, 30)]
        data = io.BytesIO("\n".join(lines).encode())
        mapping = {**self.mapping, "unit_price": None}
        rows = preview_rows(data, "csv", "sales", ["Дата", "Продукт", "Брой"], mapping, limit=5)
        self.assertEqual([row.values["quantity"] for row in rows], ["1", "2", "3", "4", "5"])

    def test_xlsx_native_types(self):
        content = xlsx_bytes([
            ["Дата", "Продукт", "Брой", "Цена"],
            [datetime(2026, 3, 1, 9, 15), "Хляб", 2, 2.5],
        ])
        rows = preview_rows(io.BytesIO(content), "xlsx", "sales", self.columns, self.mapping)
        self.assertEqual(
            rows[0].values,
            {"product": "Хляб", "quantity": "2", "sold_at": "2026-03-01T09:15:00+02:00", "sold_time": None,
             "unit_price": "2.5", "total_amount": None, "currency": None},
        )
