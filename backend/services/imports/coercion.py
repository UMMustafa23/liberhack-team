"""
Базово привеждане на стойностите от файла към типа на целевото поле.

Само разпознаване на формата (число, дата, булева стойност). Бизнес
правилата — диапазони (оценка 1–5, сума > 0), съществуващ продукт,
категория на разхода, валута, дубликати — са в validation.py (стъпка 10).

coerce_value() никога не хвърля изключение: връща (стойност, грешка),
където грешката е CoercionError с машинно четим код и преводимо съобщение.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from services.imports.fields import FieldType, TargetField
from services.imports.readers import display_value


@dataclass(frozen=True)
class CoercionError:
    code: str
    message: object  # lazy преводим текст

    def as_dict(self) -> dict:
        return {"code": self.code, "message": str(self.message)}


REQUIRED = CoercionError("required", _("This field is required."))
INVALID_NUMBER = CoercionError("invalid_number", _("Not a valid number."))
INVALID_INTEGER = CoercionError("invalid_integer", _("Not a valid whole number."))
INVALID_DATE = CoercionError("invalid_date", _("Not a valid date. Use DD.MM.YYYY or YYYY-MM-DD."))
INVALID_BOOLEAN = CoercionError("invalid_boolean", _("Not a valid yes/no value."))
INVALID_TIME = CoercionError("invalid_time", _("Not a valid time. Use HH:MM or HH:MM:SS."))


def too_long(max_length: int) -> CoercionError:
    return CoercionError(
        "too_long", _("The text is too long. Maximum: %(max)s characters.") % {"max": max_length}
    )


# --- Числа ---

# Валута и единици, които често са в самата клетка: "12,50 лв.", "€ 3.20", "5 бр".
_NUMBER_NOISE = re.compile(r"(лв\.?|лева|bgn|eur|евро|€|usd|\$|gbp|£|бр\.?|pcs)", re.IGNORECASE)
_NUMBER_SPACES = re.compile(r"[\s   ']")
_PLAIN_NUMBER = re.compile(r"[+-]?\d+(\.\d+)?")


def _valid_groups(text: str, separator: str) -> bool:
    """Хилядите са на групи по 3 цифри: "1.234.567" — да, "1.2.3" — не."""
    if separator not in text:
        return True
    return bool(re.fullmatch(r"[+-]?\d{1,3}(%s\d{3})+" % re.escape(separator), text))


def parse_decimal(value) -> Decimal | None:
    """
    Число от клетка. Десетичният знак може да е запетая или точка;
    интервали и апострофи са разделители на хилядите.

    "1 234,50" → 1234.50; "1,234.50" → 1234.50; "12,5" → 12.5; "1.234.567" → 1234567.
    Една запетая без точка е винаги десетичен знак (така е в България): "1,234" → 1.234.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        # repr() дава най-краткото точно представяне: 0.1 → "0.1", а не 0.1000000000000000055…
        result = Decimal(repr(value))
        return result if result.is_finite() else None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if not isinstance(value, str):
        return None

    text = _NUMBER_SPACES.sub("", _NUMBER_NOISE.sub("", value))
    if "," in text and "." in text:
        # Последният от двата знака е десетичният, другият — разделител на хилядите.
        decimal_sep = "," if text.rfind(",") > text.rfind(".") else "."
        thousands_sep = "." if decimal_sep == "," else ","
        integer_part, _sep, fraction = text.rpartition(decimal_sep)
        if not _valid_groups(integer_part, thousands_sep):
            return None
        text = integer_part.replace(thousands_sep, "") + "." + fraction
    elif text.count(",") > 1 or text.count(".") > 1:
        separator = "," if "," in text else "."
        if not _valid_groups(text, separator):
            return None
        text = text.replace(separator, "")
    elif "," in text:
        text = text.replace(",", ".")

    if not _PLAIN_NUMBER.fullmatch(text):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def parse_integer(value) -> int | None:
    # Оценка като звезди: "★★★★☆" → 4.
    if isinstance(value, str) and value.strip() and set(value.strip()) <= {"★", "☆"}:
        return value.count("★")
    number = parse_decimal(value)
    if number is None or number != number.to_integral_value():
        return None
    return int(number)


# --- Дати ---

# Само ден-месец-година (както в България); американският ред месец/ден не се приема.
_DMY_FORMATS = (
    "%d.%m.%Y",
    "%d.%m.%Y %H:%M",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%y",
    "%d.%m.%y %H:%M",
)
_ISO_START = re.compile(r"\d{4}-\d{2}-\d{2}")
# "01.03.2026 г." / "01.03.2026г" / "01.03.2026 г., 10:30"
_YEAR_SUFFIX = re.compile(r"(?<=\d)\s*г\.?(?=\s|,|$)", re.IGNORECASE)


def _parse_date_text(text: str) -> datetime | date | None:
    text = _YEAR_SUFFIX.sub("", text.strip()).replace(",", " ")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    if _ISO_START.match(text):
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            return None
    # 01/03/2026 и 01-03-2026 → 01.03.2026
    dotted = re.sub(r"(?<=\d)[/-](?=\d)", ".", text)
    for date_format in _DMY_FORMATS:
        try:
            return datetime.strptime(dotted, date_format)
        except ValueError:
            continue
    return None


def _to_datetime(value) -> datetime | date | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return _parse_date_text(value)
    # Числа (напр. сериен номер на Excel без формат „дата“) не се тълкуват — твърде двусмислено.
    return None


def parse_date(value) -> date | None:
    parsed = _to_datetime(value)
    if parsed is None:
        return None
    if isinstance(parsed, datetime):
        if timezone.is_aware(parsed):
            parsed = timezone.localtime(parsed)
        return parsed.date()
    return parsed


def parse_datetime(value) -> datetime | None:
    """Дата и час; без часова зона се приемат за местно време (Europe/Sofia)."""
    parsed = _to_datetime(value)
    if parsed is None:
        return None
    if not isinstance(parsed, datetime):
        parsed = datetime.combine(parsed, time.min)
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_default_timezone())
    return parsed


# "7:06", "07:06:11", "7:06:11.500", "7.06 ч.", "7:06 PM"
_TIME_RE = re.compile(
    r"^(?P<h>\d{1,2})[:.](?P<m>\d{2})(?:[:.](?P<s>\d{2})(?:[.,]\d+)?)?\s*(?:ч\.?)?\s*(?P<ampm>am|pm)?$",
    re.IGNORECASE,
)


def parse_time(value) -> time | None:
    """Час от отделна колона: текст „ЧЧ:ММ[:СС]“ (и AM/PM) или стойност time/datetime от XLSX."""
    if isinstance(value, datetime):
        return value.time().replace(microsecond=0, tzinfo=None)
    if isinstance(value, time):
        return value.replace(microsecond=0, tzinfo=None)
    if not isinstance(value, str):
        return None
    match = _TIME_RE.match(value.strip())
    if not match:
        return None
    hour, minute, second = int(match["h"]), int(match["m"]), int(match["s"] or 0)
    ampm = (match["ampm"] or "").lower()
    if ampm:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if ampm == "pm" else 0)
    try:
        return time(hour, minute, second)
    except ValueError:
        return None


def merge_sale_time(values: dict) -> None:
    """
    Продажби: часът от отделна колона (sold_time) замества часа в sold_at; датата
    остава (по местно време). Стойностите са вече приведени (datetime и time).
    """
    sold_time = values.get("sold_time")
    sold_at = values.get("sold_at")
    if sold_time is None or sold_at is None:
        return
    values["sold_at"] = timezone.make_aware(
        datetime.combine(timezone.localtime(sold_at).date(), sold_time),
        timezone.get_default_timezone(),
    )


# --- Булеви ---

_TRUE = {"1", "true", "yes", "y", "on", "x", "✓", "✔", "да", "д", "активен", "активна", "активно",
         "active", "enabled", "наличен", "налично"}
_FALSE = {"0", "false", "no", "n", "off", "не", "н", "неактивен", "неактивна", "неактивно",
          "inactive", "disabled", "няма", "изчерпан"}


def parse_boolean(value) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().casefold()
        if text in _TRUE:
            return True
        if text in _FALSE:
            return False
    return None


# --- Общо ---


def is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def coerce_value(value, field: TargetField):
    """(приведена стойност, CoercionError | None). Празна клетка → None."""
    if is_blank(value):
        return None, (REQUIRED if field.required else None)

    if field.type == FieldType.TEXT:
        text = display_value(value)
        if field.max_length and len(text) > field.max_length:
            return None, too_long(field.max_length)
        return text, None

    parsers = {
        FieldType.DECIMAL: (parse_decimal, INVALID_NUMBER),
        FieldType.INTEGER: (parse_integer, INVALID_INTEGER),
        FieldType.DATE: (parse_date, INVALID_DATE),
        FieldType.DATETIME: (parse_datetime, INVALID_DATE),
        FieldType.TIME: (parse_time, INVALID_TIME),
        FieldType.BOOLEAN: (parse_boolean, INVALID_BOOLEAN),
    }
    parser, error = parsers[field.type]
    result = parser(value)
    return (result, None) if result is not None else (None, error)


def to_json(value):
    """Приведена стойност за JSON отговор (Decimal → низ, за да не се губи точност)."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return timezone.localtime(value).isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    return value
