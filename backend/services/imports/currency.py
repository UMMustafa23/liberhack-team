"""
Валута на сумите при импорт (стъпка 10).

Валутата на реда се взима от колоната "currency" (ако е съпоставена) и от
означенията в самите клетки със суми ("12,50 лв.", "€ 3.20"). Без нито едно
от двете се приема валутата на бизнеса.

BGN ↔ EUR се превръщат по фиксирания курс 1 EUR = 1,95583 BGN (България е
в еврозоната от 01.01.2026 — старите отчети често са в лева). Други чужди
валути не се превръщат: редът се отхвърля, защото курсът зависи от датата.
"""
import re
from decimal import ROUND_HALF_UP, Decimal

BGN_PER_EUR = Decimal("1.95583")
CENT = Decimal("0.01")

# Означение в клетката → ISO код. Редът е важен: "лева" преди "лв".
_CELL_MARKERS = (
    (re.compile(r"лева|лв\.?|bgn", re.IGNORECASE), "BGN"),
    (re.compile(r"евро|€|eur", re.IGNORECASE), "EUR"),
    (re.compile(r"\$|usd", re.IGNORECASE), "USD"),
    (re.compile(r"£|gbp", re.IGNORECASE), "GBP"),
)

# Стойност в колоната "currency" → ISO код.
_CURRENCY_NAMES = {
    "bgn": "BGN", "лв": "BGN", "лв.": "BGN", "лева": "BGN", "лев": "BGN",
    "eur": "EUR", "€": "EUR", "евро": "EUR", "euro": "EUR",
    "usd": "USD", "$": "USD", "долар": "USD", "долара": "USD", "dollar": "USD",
    "gbp": "GBP", "£": "GBP", "паунд": "GBP", "паунда": "GBP", "pound": "GBP",
}
_ISO_CODE = re.compile(r"[A-Za-z]{3}")


def currency_in_cell(value) -> str | None:
    """ISO код, ако в текста на клетката има означение на валута; иначе None."""
    if not isinstance(value, str):
        return None
    for pattern, code in _CELL_MARKERS:
        if pattern.search(value):
            return code
    return None


def parse_currency(text: str) -> str | None:
    """
    Стойност от колоната "currency" → ISO код (главни букви).
    Непознат 3-буквен код също се връща (напр. "CHF") — той е чужда валута,
    а не грешка във формата. None — текстът не прилича на валута.
    """
    key = text.strip().casefold()
    if key in _CURRENCY_NAMES:
        return _CURRENCY_NAMES[key]
    if _ISO_CODE.fullmatch(key):
        return key.upper()
    return None


def can_convert(source: str, target: str) -> bool:
    return {source, target} == {"BGN", "EUR"}


def convert(amount: Decimal, source: str, target: str) -> Decimal:
    """Сума от source в target по фиксирания курс, закръглена до цент. Само BGN ↔ EUR."""
    if source == target:
        return amount
    if source == "BGN" and target == "EUR":
        result = amount / BGN_PER_EUR
    elif source == "EUR" and target == "BGN":
        result = amount * BGN_PER_EUR
    else:
        raise ValueError(f"No fixed rate for {source} → {target}")
    return result.quantize(CENT, rounding=ROUND_HALF_UP)
