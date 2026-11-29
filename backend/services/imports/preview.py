"""
Преглед на първите N реда от файла в целевите полета (стъпка 9).

Нищо не се записва в Sale/Expense/... — само се показва как ще бъдат
прочетени стойностите при текущото съпоставяне.
"""
from dataclasses import dataclass, field as dataclass_field
from itertools import islice

from services.imports.coercion import coerce_value, merge_sale_time, to_json
from services.imports.fields import get_fields
from services.imports.readers import iter_rows

DEFAULT_PREVIEW_ROWS = 10
MAX_PREVIEW_ROWS = 50


@dataclass
class PreviewRow:
    row: int
    values: dict
    errors: dict = dataclass_field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"row": self.row, "values": self.values, "errors": self.errors}


def build_row(line_number: int, raw: list, positions: dict, fields) -> PreviewRow:
    """Един ред от файла → стойности по полета + грешки по полета."""
    result = PreviewRow(row=line_number, values={})
    coerced = {}
    for target in fields:
        position = positions.get(target.name)
        if position is None:
            # Полето не е съпоставено с колона.
            coerced[target.name] = None
            continue
        raw_value = raw[position] if position < len(raw) else None
        value, error = coerce_value(raw_value, target)
        coerced[target.name] = value
        if error:
            result.errors[target.name] = [error.as_dict()]
    # Прегледът показва датата с часа от отделната колона — както ще се запише.
    merge_sale_time(coerced)
    result.values = {name: to_json(value) for name, value in coerced.items()}
    return result


def preview_rows(fileobj, file_type: str, data_type: str, columns: list[str], mapping: dict,
                 limit: int = DEFAULT_PREVIEW_ROWS) -> list[PreviewRow]:
    """
    Първите limit реда с данни (заглавният ред се пропуска).
    mapping трябва да е валидно (вж. mapping.mapping_errors).
    """
    fields = get_fields(data_type)
    index = {name: position for position, name in enumerate(columns)}
    positions = {name: index[column] for name, column in mapping.items() if column}

    rows = iter_rows(fileobj, file_type)
    next(rows, None)  # заглавен ред
    try:
        return [build_row(line, raw, positions, fields) for line, raw in islice(rows, limit)]
    finally:
        rows.close()
        fileobj.seek(0)
