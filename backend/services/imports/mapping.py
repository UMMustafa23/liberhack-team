"""
Съпоставяне на колоните от файла с целевите полета (стъпка 9).

Форматът на съпоставянето (ImportBatch.column_mapping) е речник
„поле → име на колона“ с ключ за всяко поле от вида данни:

    {"product": "Продукт", "quantity": "Брой", "sold_at": "Дата",
     "unit_price": "Цена", "total_amount": null}

null означава, че полето не се попълва от файла.
"""
import re
from difflib import SequenceMatcher

from django.utils.translation import gettext_lazy as _

from services.imports.fields import TargetField, get_fields

# Праг за нечетко съвпадение (печатни грешки: "quantiy", "колчество").
FUZZY_THRESHOLD = 0.88
# По-къси заглавия се сравняват само точно — иначе "бр" ≈ "бф" и т.н.
FUZZY_MIN_LENGTH = 4

# Текст в скоби обикновено е мерна единица или валута: "Цена (лв.)", "Amount [EUR]".
_BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}")
_SEPARATORS = re.compile(r"[_\-.,:;/\\|#№*'\"`’„“”«»]+")
_SPACES = re.compile(r"\s+")
# Валута/единица като отделна дума в края или началото: "Сума лв", "EUR amount".
_UNIT_WORDS = {"лв", "лева", "bgn", "eur", "евро", "€", "usd", "$", "бр", "pcs"}


def normalize_header(header: str) -> str:
    """Заглавие на колона във вид за сравнение: малки букви, без пунктуация и скоби."""
    text = str(header).replace("﻿", "").replace("\xa0", " ")
    text = _BRACKETS.sub(" ", text.casefold())
    text = _SEPARATORS.sub(" ", text)
    words = _SPACES.sub(" ", text).strip().split(" ")
    # "бр" и "pcs" са и самостоятелни синоними на quantity — махат се само ако има и друга дума.
    if len(words) > 1:
        words = [word for word in words if word not in _UNIT_WORDS] or words
    return " ".join(words)


def _synonyms(field: TargetField) -> set[str]:
    # Името на полето също е синоним ("sold_at" → "sold at").
    return {normalize_header(field.name), *(normalize_header(s) for s in field.synonyms)}


def _score(normalized: str, synonyms: set[str]) -> float:
    if not normalized:
        return 0.0
    if normalized in synonyms:
        return 1.0
    if len(normalized) < FUZZY_MIN_LENGTH:
        return 0.0
    best = max(SequenceMatcher(None, normalized, synonym).ratio() for synonym in synonyms)
    return best if best >= FUZZY_THRESHOLD else 0.0


def empty_mapping(data_type: str) -> dict[str, str | None]:
    return {field.name: None for field in get_fields(data_type)}


def detect_mapping(data_type: str, columns: list[str]) -> dict[str, str | None]:
    """
    Автоматично предложение за съпоставяне.

    Всяка колона отива в най-много едно поле и обратно. При конкуренция
    печели по-високата оценка, после по-ранното поле (задължителните са
    първи в схемата), после по-лявата колона.
    """
    fields = get_fields(data_type)
    normalized = [normalize_header(column) for column in columns]

    candidates = []
    for field_index, field in enumerate(fields):
        synonyms = _synonyms(field)
        for column_index, header in enumerate(normalized):
            score = _score(header, synonyms)
            if score:
                candidates.append((-score, field_index, column_index))
    candidates.sort()

    mapping = empty_mapping(data_type)
    used_columns = set()
    for _neg_score, field_index, column_index in candidates:
        field_name = fields[field_index].name
        if mapping[field_name] is None and column_index not in used_columns:
            mapping[field_name] = columns[column_index]
            used_columns.add(column_index)
    return mapping


def mapping_errors(data_type: str, columns: list[str], mapping) -> dict[str, list]:
    """
    Проверка на съпоставяне от потребителя. Връща {поле: [съобщения]};
    общите грешки (непознати полета, грешен формат) са под ключ "non_field_errors".
    Празен речник — съпоставянето е валидно.
    """
    if not isinstance(mapping, dict):
        return {"non_field_errors": [_("The mapping must be an object: {field: column}.")]}

    fields = get_fields(data_type)
    known = {field.name for field in fields}
    errors: dict[str, list] = {}

    unknown = sorted(str(key) for key in mapping if key not in known)
    if unknown:
        errors["non_field_errors"] = [
            _("Unknown fields: %(fields)s.") % {"fields": ", ".join(unknown)}
        ]

    available = set(columns)
    used_by: dict[str, str] = {}
    for field in fields:
        column = mapping.get(field.name)
        if column is None or column == "":
            if field.required:
                errors.setdefault(field.name, []).append(_("This field is required."))
            continue
        if not isinstance(column, str):
            errors.setdefault(field.name, []).append(_("The column name must be a string."))
        elif column not in available:
            errors.setdefault(field.name, []).append(
                _("The file has no column “%(column)s”.") % {"column": column[:200]}
            )
        elif column in used_by:
            errors.setdefault(field.name, []).append(
                _("The column “%(column)s” is already mapped to “%(field)s”.")
                % {"column": column, "field": used_by[column]}
            )
        else:
            used_by[column] = field.name
    return errors


def clean_mapping(data_type: str, mapping: dict) -> dict[str, str | None]:
    """Пълен речник с ключ за всяко поле (празен низ → null). Вика се след mapping_errors()."""
    result = empty_mapping(data_type)
    for name in result:
        result[name] = mapping.get(name) or None
    return result


def missing_required(data_type: str, mapping: dict) -> list[str]:
    return [field.name for field in get_fields(data_type) if field.required and not mapping.get(field.name)]


def unmapped_columns(columns: list[str], mapping: dict) -> list[str]:
    used = {column for column in mapping.values() if column}
    return [column for column in columns if column not in used]
