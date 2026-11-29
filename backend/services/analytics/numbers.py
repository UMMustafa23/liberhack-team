"""Закръгляне и сравнения. Всичко е Decimal; None означава „няма данни“ (не е нула)."""
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
UNITS = Decimal("0.001")
PERCENT = Decimal("0.1")
PERCENT_FINE = Decimal("0.01")
HUNDRED = Decimal("100")


def money(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def money_up(value) -> Decimal | None:
    """Закръгляне нагоре до стотинка (за цени, които не бива да падат под цел)."""
    if value is None:
        return None
    return Decimal(value).quantize(CENT, rounding=ROUND_CEILING)


def units(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value).quantize(UNITS, rounding=ROUND_HALF_UP)


def percent(part, whole) -> Decimal | None:
    """part / whole × 100, до 0,1. None, ако някое липсва или whole е 0."""
    if part is None or whole is None or whole == 0:
        return None
    return (Decimal(part) * HUNDRED / Decimal(whole)).quantize(PERCENT, rounding=ROUND_HALF_UP)


def percent_floor(part, whole) -> Decimal | None:
    """
    part / whole × 100, до 0,01, отрязано (ROUND_DOWN) — за реалния марж при
    закръглена цена: показаната стойност никога не е по-висока от истинската
    (за неотрицателни стойности).
    """
    if part is None or whole is None or whole == 0:
        return None
    return (Decimal(part) * HUNDRED / Decimal(whole)).quantize(PERCENT_FINE, rounding=ROUND_DOWN)


def subtract(a, b):
    """a − b; None, ако някое от двете липсва."""
    if a is None or b is None:
        return None
    return a - b


def compare(value, previous, *, is_percent: bool = False) -> dict:
    """
    Сравнение с предходния период.

    change     — абсолютна разлика (за проценти — в процентни пунктове);
    change_pct — относителна промяна в %. None, ако предходната стойност липсва
                 или е 0 (ръст „от нищо“ не може да се изрази в проценти),
                 и винаги за показатели, които вече са проценти.
    """
    change = subtract(value, previous)
    change_pct = None
    if not is_percent and change is not None and previous != 0:
        change_pct = percent(change, abs(previous))
    return {"value": value, "previous": previous, "change": change, "change_pct": change_pct}
