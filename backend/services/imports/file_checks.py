"""
Проверки на качен файл за импорт (CSV/XLSX), преди да се чете съдържанието.

Типът се определя по разширението и се потвърждава по съдържанието —
MIME типът от браузъра не се използва, защото клиентът го задава свободно.
Лимитите идват от settings (стойностите са в .env, вж. .env.example).
"""
import hashlib
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from django.conf import settings
from django.utils.translation import gettext_lazy as _

from services.imports.errors import ImportFileError
from services.imports.readers import ParsedTable, read_table

ALLOWED_EXTENSIONS = {".csv": "csv", ".xlsx": "xlsx"}

# Задължителни части на OOXML работна книга.
XLSX_REQUIRED_ENTRIES = {"[Content_Types].xml", "xl/workbook.xml"}
# Макроси — не се приемат (.xlsm, преименуван на .xlsx).
XLSX_FORBIDDEN_ENTRIES = {"xl/vbaProject.bin"}
# Степента на компресия се проверява само за записи над 1 MB:
# малките XML файлове (напр. празни листове) се компресират много силно.
XLSX_RATIO_CHECK_MIN_SIZE = 1024 * 1024

MAX_FILE_NAME_LENGTH = 255
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class ImportLimits:
    max_file_size: int
    max_rows: int
    max_columns: int
    xlsx_max_uncompressed_size: int
    xlsx_max_compression_ratio: int
    xlsx_max_entries: int

    @classmethod
    def from_settings(cls) -> "ImportLimits":
        return cls(
            max_file_size=settings.IMPORT_MAX_FILE_SIZE,
            max_rows=settings.IMPORT_MAX_ROWS,
            max_columns=settings.IMPORT_MAX_COLUMNS,
            xlsx_max_uncompressed_size=settings.IMPORT_XLSX_MAX_UNCOMPRESSED_SIZE,
            xlsx_max_compression_ratio=settings.IMPORT_XLSX_MAX_COMPRESSION_RATIO,
            xlsx_max_entries=settings.IMPORT_XLSX_MAX_ENTRIES,
        )


@dataclass
class InspectedFile:
    file_name: str
    file_type: str
    file_size: int
    sha256: str
    table: ParsedTable = field(repr=False)


def clean_file_name(name: str) -> str:
    """Само името (без път), без управляващи символи, до 255 знака. Кирилицата се запазва."""
    name = unicodedata.normalize("NFC", name or "")
    name = PurePosixPath(name.replace("\\", "/")).name
    name = _CONTROL_CHARS.sub("", name).strip()
    if len(name) > MAX_FILE_NAME_LENGTH:
        suffix = PurePosixPath(name).suffix[:10]
        name = name[: MAX_FILE_NAME_LENGTH - len(suffix)] + suffix
    return name


def detect_file_type(name: str) -> str:
    suffix = PurePosixPath(name).suffix.lower()
    file_type = ALLOWED_EXTENSIONS.get(suffix)
    if file_type is None:
        raise ImportFileError(
            _("Unsupported file type. Upload a .csv or .xlsx file."), code="unsupported_type"
        )
    return file_type


def check_size(size: int | None, limits: ImportLimits) -> None:
    if not size:
        raise ImportFileError(_("The file is empty."), code="empty_file")
    if size > limits.max_file_size:
        raise ImportFileError(
            _("The file is too large. Maximum size: %(size)s MB.")
            % {"size": limits.max_file_size // (1024 * 1024)},
            code="file_too_large",
        )


def check_csv_content(fileobj) -> None:
    """CSV е текст: NUL байт означава двоичен файл (напр. преименуван .xlsx или .exe)."""
    fileobj.seek(0)
    head = fileobj.read(8192)
    fileobj.seek(0)
    if head.startswith(b"PK\x03\x04"):
        raise ImportFileError(
            _("The file looks like an Excel workbook. Save it as .xlsx and upload it again."),
            code="content_mismatch",
        )
    if b"\x00" in head:
        raise ImportFileError(_("The file is not a valid CSV text file."), code="content_mismatch")


def check_xlsx_archive(fileobj, limits: ImportLimits) -> None:
    """
    XLSX е ZIP архив. Преди да се отвори с openpyxl проверяваме:
    структурата (OOXML работна книга, без макроси) и защитата от zip бомби —
    брой файлове, общ разархивиран размер и степен на компресия.

    Декларираните размери в архива са надеждни: zipfile не връща повече
    байта от file_size на записа, а при несъответствие хвърля грешка за CRC.
    """
    fileobj.seek(0)
    if not zipfile.is_zipfile(fileobj):
        raise ImportFileError(_("The file is not a valid .xlsx workbook."), code="content_mismatch")
    fileobj.seek(0)
    try:
        with zipfile.ZipFile(fileobj) as archive:
            entries = archive.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError):
        raise ImportFileError(_("The file is not a valid .xlsx workbook."), code="content_mismatch")
    finally:
        fileobj.seek(0)

    if len(entries) > limits.xlsx_max_entries:
        raise ImportFileError(_("The workbook structure is too complex."), code="xlsx_too_complex")

    names = {entry.filename for entry in entries}
    if not XLSX_REQUIRED_ENTRIES <= names:
        raise ImportFileError(_("The file is not a valid .xlsx workbook."), code="content_mismatch")
    if names & XLSX_FORBIDDEN_ENTRIES:
        raise ImportFileError(
            _("Workbooks with macros are not accepted. Save the file as a regular .xlsx."),
            code="xlsx_macros",
        )

    total = 0
    for entry in entries:
        if entry.flag_bits & 0x1:  # криптиран запис
            raise ImportFileError(
                _("Password-protected workbooks are not supported."), code="xlsx_encrypted"
            )
        total += entry.file_size
        if entry.file_size > XLSX_RATIO_CHECK_MIN_SIZE and (
            entry.compress_size == 0
            or entry.file_size / entry.compress_size > limits.xlsx_max_compression_ratio
        ):
            raise ImportFileError(_("The workbook is suspiciously compressed."), code="xlsx_bomb")
    if total > limits.xlsx_max_uncompressed_size:
        raise ImportFileError(_("The workbook contains too much data."), code="xlsx_bomb")


def sha256_of(fileobj) -> str:
    fileobj.seek(0)
    digest = hashlib.sha256()
    for chunk in iter(lambda: fileobj.read(64 * 1024), b""):
        digest.update(chunk)
    fileobj.seek(0)
    return digest.hexdigest()


def inspect_upload(uploaded_file, limits: ImportLimits | None = None) -> InspectedFile:
    """
    Пълна проверка на качения файл: име, размер, съдържание, таблица.
    Нищо не се записва — при проблем се хвърля ImportFileError.
    """
    limits = limits or ImportLimits.from_settings()
    file_name = clean_file_name(uploaded_file.name)
    file_type = detect_file_type(file_name)
    check_size(uploaded_file.size, limits)

    if file_type == "csv":
        check_csv_content(uploaded_file)
    else:
        check_xlsx_archive(uploaded_file, limits)

    table = read_table(uploaded_file, file_type, limits)
    return InspectedFile(
        file_name=file_name,
        file_type=file_type,
        file_size=uploaded_file.size,
        sha256=sha256_of(uploaded_file),
        table=table,
    )
