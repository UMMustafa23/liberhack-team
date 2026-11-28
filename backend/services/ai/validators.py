"""
Проверки на входа и изхода на LLM.

Вход: от текстовете се махат имейли, телефони и номера на карти/сметки —
на модела не се подават лични данни на клиенти.

Изход: моделът не бива да измисля показатели. Всяко число в текста на отговора
трябва да присъства във входните данни (точно или закръглено), а всеки цитиран
показател (metric_keys) — да съществува във входа.
"""
import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from services.ai.errors import AIUngroundedResponse

REDACTED = "[скрито]"

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,4})?\b")
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
# Международен формат (+359…, 00359…) или национален, започващ с 0 (088…, 02…).
PHONE_RE = re.compile(r"(?<![\w.])(?:(?:\+|00)\d{1,3}[\s-]?|0)\d{2,3}(?:[\s-]?\d{2,4}){2,3}(?![\w.])")

NUMBER_RE = re.compile(r"(?<![\w.,])[-−]?\d+(?:[.,]\d+)?")
DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")

# Малки цели числа („3 стъпки“, „2 продукта“) не се проверяват.
SMALL_INT_LIMIT = 10


def redact_text(text: str) -> str:
    for pattern in (EMAIL_RE, IBAN_RE, CARD_RE, PHONE_RE):
        text = pattern.sub(REDACTED, text)
    return text


def redact(value):
    """Рекурсивно чисти низовете в dict/list (ключовете не се променят)."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {key: redact(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


def _to_decimal(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace("−", "-").replace(",", "."))
    except InvalidOperation:
        return None


def _numbers_in_text(text: str) -> list[Decimal]:
    # Датите (2026-03-01) се разглеждат като дата, а не като три числа.
    text = DATE_RE.sub(" ", text)
    return [n for n in (_to_decimal(m.group()) for m in NUMBER_RE.finditer(text)) if n is not None]


def _variants(number: Decimal) -> set[Decimal]:
    """Числото, модулът му и закръгленията до 0, 1 и 2 знака."""
    result = set()
    for value in (number, abs(number)):
        result.add(value.normalize())
        for exp in ("1", "0.1", "0.01"):
            result.add(value.quantize(Decimal(exp), rounding=ROUND_HALF_UP).normalize())
    return result


def known_numbers(data) -> set[Decimal]:
    found: set[Decimal] = set()

    def walk(value):
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float, Decimal)):
            found.update(_variants(Decimal(str(value))))
        elif isinstance(value, str):
            for number in _numbers_in_text(value):
                found.update(_variants(number))
        elif isinstance(value, (date, datetime)):
            return
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)

    walk(data)
    return found


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def ungrounded_numbers(result: dict, snapshot) -> list[str]:
    """Числата от текстовете на отговора, които ги няма във входните данни."""
    allowed = known_numbers(snapshot)
    missing = []
    for text in _strings(result):
        for number in _numbers_in_text(text):
            if number == number.to_integral_value() and abs(number) <= SMALL_INT_LIMIT:
                continue
            if number.normalize() not in allowed and abs(number).normalize() not in allowed:
                missing.append(str(number))
    return sorted(set(missing))


def check_grounding(result: dict, snapshot: dict, *, metric_keys: set[str]) -> None:
    """
    AIUngroundedResponse, ако отговорът съдържа непознати числа или цитира
    показатели, които не са подадени (metric_keys — ключовете от snapshot["metrics"]).
    """
    unknown_metrics = sorted(
        {key for key in _cited_metrics(result) if key not in metric_keys}
    )
    numbers = ungrounded_numbers(result, snapshot)
    if unknown_metrics or numbers:
        raise AIUngroundedResponse(
            "ungrounded_response",
            details={"unknown_metrics": unknown_metrics, "unknown_numbers": numbers},
        )


def _cited_metrics(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "metric_keys" and isinstance(item, list):
                yield from (str(k) for k in item)
            else:
                yield from _cited_metrics(item)
    elif isinstance(value, list):
        for item in value:
            yield from _cited_metrics(item)
