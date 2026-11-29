"""
Четене на таблица от CSV/XLSX файл.

Първият непразен ред е заглавният (имена на колони). Празните редове се
пропускат. Стойностите не се тълкуват — съпоставянето на колони и
валидацията на данните са в следващите стъпки (9 и 10).

iter_rows() се ползва и по-късно (preview, потвърждаване на импорта),
затова форматът на редовете е общ: списък от „сурови“ стойности.
"""
import csv
import io
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import TYPE_CHECKING

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

from services.imports.errors import ImportFileError

if TYPE_CHECKING:
    from services.imports.file_checks import ImportLimits

# Кодировки за CSV по ред на опитване. Excel на български Windows
# записва „CSV (разделен със запетаи)“ в Windows-1251.
CSV_ENCODINGS = ("utf-8-sig", "cp1251")
CSV_DELIMITERS = (",", ";", "\t", "|")

SAMPLE_ROWS = 5
SAMPLE_CELL_MAX_LENGTH = 200


@dataclass
class ParsedTable:
    columns: list[str]
    row_count: int
    sample_rows: list[list[str]]


def decode_csv(raw: bytes) -> str:
    for encoding in CSV_ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ImportFileError(
        _("Could not read the file encoding. Save the CSV as UTF-8 and try again."),
        code="csv_encoding",
    )


def detect_delimiter(text: str) -> str:
    """Разделителят, който се среща най-често в заглавния ред (по подразбиране запетая)."""
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    counts = {delimiter: first_line.count(delimiter) for delimiter in CSV_DELIMITERS}
    best = max(counts, key=counts.get)
    return best if counts[best] else ","


def _iter_csv(fileobj) -> Iterator[list]:
    fileobj.seek(0)
    text = decode_csv(fileobj.read())
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=detect_delimiter(text))
    try:
        for row in reader:
            yield row
    except csv.Error:
        raise ImportFileError(_("The CSV file is malformed."), code="csv_malformed")


def _iter_xlsx(fileobj) -> Iterator[list]:
    # openpyxl чете XML безопасно (без XXE и „billion laughs“) само ако е инсталиран defusedxml.
    from openpyxl import load_workbook
    from openpyxl.xml import DEFUSEDXML

    if not DEFUSEDXML:
        raise ImproperlyConfigured("defusedxml трябва да е инсталиран за импорт на XLSX.")

    fileobj.seek(0)
    try:
        workbook = load_workbook(fileobj, read_only=True, data_only=True)
    except Exception:
        # openpyxl хвърля различни изключения (KeyError, ValueError, BadZipFile, грешки на defusedxml).
        raise ImportFileError(_("The file is not a valid .xlsx workbook."), code="content_mismatch")
    try:
        if not workbook.worksheets:
            raise ImportFileError(_("The workbook has no sheets."), code="empty_table")
        # Импортира се само първият лист.
        sheet = workbook.worksheets[0]
        # Размерите от файла (<dimension>) не са надеждни: при "A1:XFD1048576" openpyxl
        # би допълвал всеки ред до 16 384 празни клетки. Без тях редовете съдържат
        # само реално записаните клетки (ограничени от лимита за разархивиран размер).
        sheet.reset_dimensions()
        try:
            for row in sheet.iter_rows(values_only=True):
                yield list(row)
        except ImportFileError:
            raise
        except Exception:
            raise ImportFileError(_("The file is not a valid .xlsx workbook."), code="content_mismatch")
    finally:
        workbook.close()


def _is_empty(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _trim(row: list) -> list:
    """Без празните клетки в края на реда."""
    end = len(row)
    while end and _is_empty(row[end - 1]):
        end -= 1
    return row[:end]


def iter_rows(fileobj, file_type: str) -> Iterator[tuple[int, list]]:
    """
    (номер на реда във файла, стойности) за всеки непразен ред.
    Номерата започват от 1 — както ги вижда потребителят в Excel.
    """
    source = _iter_csv(fileobj) if file_type == "csv" else _iter_xlsx(fileobj)
    for line_number, row in enumerate(source, start=1):
        row = _trim(row)
        if row:
            yield line_number, row


def display_value(value) -> str:
    """Стойност на клетка като текст (за заглавия и примерни редове)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time.min else value.isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def parse_header(row: list, line_number: int, max_columns: int) -> list[str]:
    if len(row) > max_columns:
        raise ImportFileError(
            _("Too many columns. Maximum: %(max)s.") % {"max": max_columns}, code="too_many_columns"
        )
    columns = [display_value(value) for value in row]
    seen = set()
    for index, name in enumerate(columns, start=1):
        if not name:
            raise ImportFileError(
                _("Column %(index)s in the header row (row %(row)s) has no name.")
                % {"index": index, "row": line_number},
                code="header_empty",
            )
        key = name.casefold()
        if key in seen:
            raise ImportFileError(
                _("Duplicate column name: “%(name)s”.") % {"name": name[:SAMPLE_CELL_MAX_LENGTH]},
                code="header_duplicate",
            )
        seen.add(key)
    return columns


def read_table(fileobj, file_type: str, limits: "ImportLimits") -> ParsedTable:
    """Заглавия, брой редове с данни и първите няколко реда за преглед."""
    rows = iter_rows(fileobj, file_type)
    try:
        header_line, header = next(rows)
    except StopIteration:
        raise ImportFileError(_("The file contains no data."), code="empty_table")
    columns = parse_header(header, header_line, limits.max_columns)

    row_count = 0
    sample_rows = []
    for line_number, row in rows:
        if len(row) > len(columns):
            raise ImportFileError(
                _("Row %(row)s has more values than there are columns in the header.")
                % {"row": line_number},
                code="row_too_long",
            )
        row_count += 1
        if row_count > limits.max_rows:
            raise ImportFileError(
                _("Too many rows. Maximum: %(max)s.") % {"max": limits.max_rows}, code="too_many_rows"
            )
        if len(sample_rows) < SAMPLE_ROWS:
            values = [display_value(value)[:SAMPLE_CELL_MAX_LENGTH] for value in row]
            sample_rows.append(values + [""] * (len(columns) - len(values)))

    fileobj.seek(0)
    if row_count == 0:
        raise ImportFileError(_("The file has a header row but no data rows."), code="no_data_rows")
    return ParsedTable(columns=columns, row_count=row_count, sample_rows=sample_rows)
