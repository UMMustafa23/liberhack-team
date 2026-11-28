"""
Категория на разхода от свободен текст във файла → ExpenseCategory (стъпка 10).

Разпознават се: кодът ("rent"), английският етикет ("Taxes and fees") и
синоними на английски и български. Синоним със "*" в края е представка
(хваща и окончанията: "заплат*" → "заплата", "заплати"); без "*" — цяла дума.
Търси се първо пълно съвпадение на целия текст, после по отделни думи.
"""
import re

from django.utils import translation

from apps.expenses.models import ExpenseCategory

CATEGORY_SYNONYMS: dict[str, tuple[str, ...]] = {
    ExpenseCategory.INGREDIENTS: (
        "ingredient*", "material*", "supplies", "raw", "flour", "groceries",
        "суровин*", "материал*", "съставк*", "консуматив*", "брашно", "продукти",
    ),
    ExpenseCategory.RENT: ("rent*", "lease*", "наем*"),
    ExpenseCategory.SALARIES: (
        "salar*", "wage*", "payroll", "staff",
        "заплат*", "възнагражден*", "персонал", "хонорар*",
    ),
    ExpenseCategory.UTILITIES: (
        "utilit*", "electricity", "water", "gas", "heating", "internet", "phone",
        "комунал*", "ток", "електр*", "вода", "парно", "отопление", "интернет", "телефон",
    ),
    ExpenseCategory.MARKETING: (
        "marketing", "advert*", "ads", "promo*",
        "маркетинг*", "реклам*", "промоци*",
    ),
    ExpenseCategory.EQUIPMENT: (
        "equipment", "machine*", "tools", "hardware", "furniture",
        "оборудван*", "техника", "машин*", "инструмент*", "обзавежд*",
    ),
    ExpenseCategory.DELIVERY: (
        "deliver*", "shipping", "transport*", "courier*", "logistic*", "fuel",
        "доставка", "доставки", "куриер*", "транспорт*", "логистик*", "гориво",
    ),
    ExpenseCategory.TAXES: (
        "tax*", "fee*", "vat", "duty", "duties",
        "данък", "данъци", "данъч*", "такс*", "ддс", "осигуров*",
    ),
    ExpenseCategory.OTHER: ("other", "misc*", "друг*", "разни"),
}

_WORD = re.compile(r"\w+", re.UNICODE)


def _normalize(text: str) -> str:
    return " ".join(_WORD.findall(text.casefold()))


def _english_labels() -> dict[str, str]:
    with translation.override("en"):
        return {_normalize(str(label)): value for value, label in ExpenseCategory.choices}


def _word_matches(word: str, synonym: str) -> bool:
    if synonym.endswith("*"):
        return word.startswith(synonym[:-1])
    return word == synonym


def match_expense_category(text: str) -> str | None:
    """Код на категорията или None, ако текстът не се разпознава."""
    normalized = _normalize(text)
    if not normalized:
        return None
    if normalized in ExpenseCategory.values:
        return normalized
    labels = _english_labels()
    if normalized in labels:
        return labels[normalized]

    # Някоя от думите е синоним: "наем за офиса" → rent. Печели първата дума отляво.
    for word in normalized.split():
        for category, synonyms in CATEGORY_SYNONYMS.items():
            if any(_word_matches(word, s) for s in synonyms):
                return category
    return None
