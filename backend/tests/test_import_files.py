"""Проверка и четене на файлове за импорт (services/imports) — без база данни."""
import io
import zipfile
from datetime import date, datetime

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from openpyxl import Workbook

from services.imports.errors import ImportFileError
from services.imports.file_checks import ImportLimits, clean_file_name, inspect_upload

LIMITS = ImportLimits(
    max_file_size=1024 * 1024,
    max_rows=100,
    max_columns=10,
    xlsx_max_uncompressed_size=10 * 1024 * 1024,
    xlsx_max_compression_ratio=100,
    xlsx_max_entries=50,
)

SALES_CSV = "Дата,Продукт,Количество,Цена\n2026-03-01,Хляб,2,2.50\n2026-03-02,Кифла,5,0.80\n"


def csv_file(text: str, name="продажби.csv", encoding="utf-8") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, text.encode(encoding), content_type="text/csv")


def xlsx_bytes(rows) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def xlsx_file(rows, name="продажби.xlsx") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, xlsx_bytes(rows), content_type="application/octet-stream")


def rebuild_xlsx(rows, replace=None, extra=None) -> bytes:
    """XLSX с подменени или добавени записи в ZIP архива (за атаки)."""
    source = zipfile.ZipFile(io.BytesIO(xlsx_bytes(rows)))
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in source.namelist():
            data = source.read(name)
            if replace and name in replace:
                data = replace[name](data)
            archive.writestr(name, data)
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return output.getvalue()


class InspectTestMixin:
    def inspect(self, uploaded, limits=LIMITS):
        return inspect_upload(uploaded, limits)

    def assertRejected(self, uploaded, code, limits=LIMITS):
        with self.assertRaises(ImportFileError) as ctx:
            self.inspect(uploaded, limits)
        self.assertEqual(ctx.exception.code, code, str(ctx.exception))
        return ctx.exception


class CsvReadingTests(InspectTestMixin, SimpleTestCase):
    def test_utf8_comma(self):
        result = self.inspect(csv_file(SALES_CSV))
        self.assertEqual(result.file_type, "csv")
        self.assertEqual(result.file_name, "продажби.csv")
        self.assertEqual(result.table.columns, ["Дата", "Продукт", "Количество", "Цена"])
        self.assertEqual(result.table.row_count, 2)
        self.assertEqual(result.table.sample_rows[0], ["2026-03-01", "Хляб", "2", "2.50"])
        self.assertEqual(len(result.sha256), 64)

    def test_utf8_bom_semicolon(self):
        result = self.inspect(csv_file("\ufeffДата;Сума\n01.03.2026;12,50\n"))
        self.assertEqual(result.table.columns, ["Дата", "Сума"])
        self.assertEqual(result.table.sample_rows, [["01.03.2026", "12,50"]])

    def test_cp1251_from_bulgarian_excel(self):
        result = self.inspect(csv_file("Продукт;Цена\nБаница;3,20\n", encoding="cp1251"))
        self.assertEqual(result.table.columns, ["Продукт", "Цена"])
        self.assertEqual(result.table.sample_rows, [["Баница", "3,20"]])

    def test_tab_delimiter_and_quotes(self):
        result = self.inspect(csv_file('Продукт\tОписание\nХляб\t"бял, 500 г"\n'))
        self.assertEqual(result.table.sample_rows, [["Хляб", "бял, 500 г"]])

    def test_quoted_newline_and_crlf(self):
        result = self.inspect(csv_file('a,b\r\n1,"ред 1\r\nред 2"\r\n2,x\r\n'))
        self.assertEqual(result.table.row_count, 2)
        self.assertEqual(result.table.sample_rows[0], ["1", "ред 1\r\nред 2"])

    def test_blank_rows_are_skipped_and_short_rows_padded(self):
        result = self.inspect(csv_file("\n\na,b,c\n\n1\n,,\n2,3\n"))
        self.assertEqual(result.table.columns, ["a", "b", "c"])
        self.assertEqual(result.table.row_count, 2)
        self.assertEqual(result.table.sample_rows, [["1", "", ""], ["2", "3", ""]])

    def test_trailing_delimiter_is_ignored(self):
        result = self.inspect(csv_file("a;b;\n1;2;\n"))
        self.assertEqual(result.table.columns, ["a", "b"])

    def test_single_column(self):
        result = self.inspect(csv_file("Отзив\nМного вкусно\n"))
        self.assertEqual(result.table.columns, ["Отзив"])
        self.assertEqual(result.table.row_count, 1)

    def test_sample_is_limited(self):
        text = "a\n" + "".join(f"{i}\n" for i in range(20))
        result = self.inspect(csv_file(text))
        self.assertEqual(result.table.row_count, 20)
        self.assertEqual(len(result.table.sample_rows), 5)

    def test_long_cell_is_truncated_in_sample(self):
        result = self.inspect(csv_file("a\n" + "я" * 500 + "\n"))
        self.assertEqual(len(result.table.sample_rows[0][0]), 200)


class TableStructureTests(InspectTestMixin, SimpleTestCase):
    def test_empty_file(self):
        self.assertRejected(csv_file(""), "empty_file")

    def test_only_blank_lines(self):
        self.assertRejected(csv_file("\n \n\n"), "empty_table")

    def test_header_without_rows(self):
        self.assertRejected(csv_file("a,b\n"), "no_data_rows")

    def test_empty_header_cell(self):
        error = self.assertRejected(csv_file("a,,c\n1,2,3\n"), "header_empty")
        self.assertIn("2", str(error))

    def test_duplicate_header_case_insensitive(self):
        self.assertRejected(csv_file("Цена,цена\n1,2\n"), "header_duplicate")

    def test_too_many_columns(self):
        header = ",".join(f"c{i}" for i in range(11))
        self.assertRejected(csv_file(header + "\n" + ",".join("1" * 11) + "\n"), "too_many_columns")

    def test_row_longer_than_header(self):
        error = self.assertRejected(csv_file("a,b\n1,2\n1,2,3\n"), "row_too_long")
        self.assertIn("3", str(error))  # номер на реда във файла

    def test_too_many_rows(self):
        text = "a\n" + "1\n" * 101
        self.assertRejected(csv_file(text), "too_many_rows")
        self.assertEqual(self.inspect(csv_file("a\n" + "1\n" * 100)).table.row_count, 100)


class FileTypeAndSizeTests(InspectTestMixin, SimpleTestCase):
    def test_extension_whitelist(self):
        for name in ("data.xls", "data.xlsm", "data.txt", "data", "data.csv.exe", "data.json"):
            with self.subTest(name=name):
                self.assertRejected(csv_file(SALES_CSV, name=name), "unsupported_type")

    def test_extension_is_case_insensitive(self):
        self.assertEqual(self.inspect(csv_file(SALES_CSV, name="DATA.CSV")).file_type, "csv")
        self.assertEqual(self.inspect(xlsx_file([["a"], [1]], name="Book.XLSX")).file_type, "xlsx")

    def test_mime_type_is_ignored(self):
        uploaded = SimpleUploadedFile("data.csv", SALES_CSV.encode(), content_type="application/x-msdownload")
        self.assertEqual(self.inspect(uploaded).file_type, "csv")

    def test_too_large(self):
        limits = ImportLimits(**{**LIMITS.__dict__, "max_file_size": 10})
        self.assertRejected(csv_file(SALES_CSV), "file_too_large", limits=limits)

    def test_csv_with_binary_content(self):
        self.assertRejected(SimpleUploadedFile("data.csv", b"MZ\x90\x00\x03\x00"), "content_mismatch")

    def test_xlsx_renamed_to_csv(self):
        error = self.assertRejected(SimpleUploadedFile("data.csv", xlsx_bytes([["a"], [1]])), "content_mismatch")
        self.assertIn(".xlsx", str(error))

    def test_text_renamed_to_xlsx(self):
        self.assertRejected(SimpleUploadedFile("data.xlsx", SALES_CSV.encode()), "content_mismatch")

    def test_zip_that_is_not_a_workbook(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("readme.txt", "hello")
        self.assertRejected(SimpleUploadedFile("data.xlsx", buffer.getvalue()), "content_mismatch")

    def test_truncated_xlsx(self):
        data = xlsx_bytes([["a"], [1]])
        self.assertRejected(SimpleUploadedFile("data.xlsx", data[: len(data) // 2]), "content_mismatch")


class XlsxTests(InspectTestMixin, SimpleTestCase):
    def test_reads_first_sheet_with_typed_values(self):
        rows = [
            ["Дата", "Продукт", "Количество", "Цена", "Час"],
            [date(2026, 3, 1), "Хляб", 2, 2.5, datetime(2026, 3, 1, 8, 30)],
            [None, None, None, None, None],
            [datetime(2026, 3, 2), "Кифла", 5.0, 0.8, None],
        ]
        result = self.inspect(xlsx_file(rows))
        self.assertEqual(result.file_type, "xlsx")
        self.assertEqual(result.table.columns, ["Дата", "Продукт", "Количество", "Цена", "Час"])
        self.assertEqual(result.table.row_count, 2)
        self.assertEqual(result.table.sample_rows[0], ["2026-03-01", "Хляб", "2", "2.5", "2026-03-01T08:30:00"])
        self.assertEqual(result.table.sample_rows[1], ["2026-03-02", "Кифла", "5", "0.8", ""])

    def test_numeric_header_becomes_text(self):
        result = self.inspect(xlsx_file([[2025, 2026], [1, 2]]))
        self.assertEqual(result.table.columns, ["2025", "2026"])

    def test_wide_formatted_sheet_is_bounded(self):
        # Стойност далеч вдясно (колона 50) — извън лимита от 10 колони.
        row = [None] * 49 + ["x"]
        self.assertRejected(xlsx_file([["a"], [1], row]), "row_too_long")

    def test_macro_workbook_is_rejected(self):
        data = rebuild_xlsx([["a"], [1]], extra={"xl/vbaProject.bin": b"\x00" * 10})
        self.assertRejected(SimpleUploadedFile("data.xlsx", data), "xlsx_macros")

    def test_zip_bomb_by_ratio(self):
        data = rebuild_xlsx([["a"], [1]], extra={"xl/media/bomb.bin": b"\x00" * (5 * 1024 * 1024)})
        self.assertLess(len(data), 100 * 1024)
        self.assertRejected(SimpleUploadedFile("data.xlsx", data), "xlsx_bomb")

    def test_total_uncompressed_size(self):
        limits = ImportLimits(**{**LIMITS.__dict__, "xlsx_max_uncompressed_size": 2000})
        self.assertRejected(xlsx_file([["a"], [1]]), "xlsx_bomb", limits=limits)

    def test_too_many_entries(self):
        extra = {f"xl/media/{i}.txt": b"x" for i in range(60)}
        data = rebuild_xlsx([["a"], [1]], extra=extra)
        self.assertRejected(SimpleUploadedFile("data.xlsx", data), "xlsx_too_complex")

    def test_xml_entities_are_rejected(self):
        # XXE / „billion laughs“: defusedxml забранява декларации на entity.
        def add_doctype(data):
            return b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]>' + data

        data = rebuild_xlsx([["a"], [1]], replace={"xl/worksheets/sheet1.xml": add_doctype})
        self.assertRejected(SimpleUploadedFile("data.xlsx", data), "content_mismatch")

    def test_defusedxml_is_active(self):
        from openpyxl.xml import DEFUSEDXML

        self.assertTrue(DEFUSEDXML)


class CleanFileNameTests(SimpleTestCase):
    def test_strips_paths(self):
        self.assertEqual(clean_file_name("../../etc/passwd.csv"), "passwd.csv")
        self.assertEqual(clean_file_name("C:\\Users\\Мария\\продажби.xlsx"), "продажби.xlsx")

    def test_strips_control_characters(self):
        self.assertEqual(clean_file_name("data\x00\n.csv"), "data.csv")

    def test_long_name_keeps_extension(self):
        name = clean_file_name("я" * 300 + ".xlsx")
        self.assertEqual(len(name), 255)
        self.assertTrue(name.endswith(".xlsx"))
