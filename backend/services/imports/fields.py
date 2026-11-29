"""
Целеви полета за импорт по вид данни (ImportBatch.data_type).

За всяко поле: тип (за привеждане на стойностите), дали е задължително,
максимална дължина за текст и синоними на заглавието на колоната
(английски и български), по които колоната се разпознава автоматично.

Синонимите се записват в „нормализиран“ вид (вж. mapping.normalize_header) —
малки букви, без пунктуация и без текст в скоби.
"""
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _


class FieldType:
    TEXT = "text"
    DECIMAL = "decimal"
    INTEGER = "integer"
    DATE = "date"
    DATETIME = "datetime"
    TIME = "time"
    BOOLEAN = "boolean"


@dataclass(frozen=True)
class TargetField:
    name: str
    label: object  # lazy преводим текст
    type: str
    required: bool = False
    max_length: int | None = None
    synonyms: tuple[str, ...] = ()


# Общи групи синоними (ползват се в няколко вида данни).
DATE_SYNONYMS = ("date", "day", "дата", "ден")
DESCRIPTION_SYNONYMS = (
    "description", "details", "note", "notes", "comment",
    "описание", "детайли", "бележка", "бележки", "коментар",
)
CATEGORY_SYNONYMS = ("category", "type", "group", "категория", "вид", "тип", "група")

# Валута на сумите в реда (по избор). Без колона се приема валутата на бизнеса
# или тази, която е изписана в самата клетка ("12,50 лв.") — вж. currency.py.
CURRENCY_FIELD = TargetField(
    "currency", _("Currency"), FieldType.TEXT, max_length=16,
    synonyms=("currency", "currency code", "curr", "ccy", "валута", "вал"),
)


SALES_FIELDS = (
    TargetField(
        "product", _("Product"), FieldType.TEXT, required=True, max_length=200,
        synonyms=(
            "product", "product name", "item", "item name", "name", "article", "goods", "sku name",
            "product detail", "product details", "item description",
            "продукт", "име на продукт", "име на продукта", "артикул", "стока", "наименование",
            "име", "изделие", "услуга",
        ),
    ),
    TargetField(
        "quantity", _("Quantity"), FieldType.DECIMAL, required=True,
        synonyms=(
            "quantity", "qty", "amount sold", "units", "units sold", "count", "pcs", "pieces",
            "transaction qty", "transaction quantity", "quantity sold", "qty sold", "order qty",
            "количество", "кол", "брой", "бр", "продадени", "продадено количество",
        ),
    ),
    TargetField(
        "sold_at", _("Sale date"), FieldType.DATETIME, required=True,
        synonyms=(
            *DATE_SYNONYMS, "sale date", "sold at", "sold on", "order date", "date of sale",
            "datetime", "timestamp", "transaction date", "transaction datetime", "sales date",
            "invoice date",
            "дата на продажба", "дата на продажбата", "дата на поръчка", "дата и час",
        ),
    ),
    # Час в отделна колона (напр. transaction_date + transaction_time): при проверката
    # се слива с датата в sold_at. Без тази колона часът идва от sold_at (или е 00:00).
    TargetField(
        "sold_time", _("Sale time"), FieldType.TIME,
        synonyms=(
            "time", "sale time", "sold time", "transaction time", "order time", "time of sale",
            "час", "час на продажба", "час на продажбата", "време",
        ),
    ),
    TargetField(
        "unit_price", _("Unit price"), FieldType.DECIMAL,
        synonyms=(
            "unit price", "price", "price per unit", "rate",
            "цена", "единична цена", "ед цена", "цена за брой", "цена на брой", "продажна цена",
        ),
    ),
    TargetField(
        "total_amount", _("Total amount"), FieldType.DECIMAL,
        synonyms=(
            "total", "total amount", "amount", "sum", "revenue", "line total", "total price",
            "сума", "общо", "обща сума", "стойност", "оборот", "приход", "обща цена",
        ),
    ),
    CURRENCY_FIELD,
)

EXPENSES_FIELDS = (
    TargetField(
        "expense_date", _("Expense date"), FieldType.DATE, required=True,
        synonyms=(
            *DATE_SYNONYMS, "expense date", "payment date", "paid on", "invoice date",
            "дата на разход", "дата на разхода", "дата на плащане", "дата на фактура",
        ),
    ),
    TargetField(
        "amount", _("Amount"), FieldType.DECIMAL, required=True,
        synonyms=(
            "amount", "total", "sum", "cost", "expense", "price", "value",
            "сума", "общо", "стойност", "разход", "цена", "размер",
        ),
    ),
    TargetField(
        "category", _("Category"), FieldType.TEXT, max_length=100,
        synonyms=(*CATEGORY_SYNONYMS, "expense category", "категория разход", "вид разход"),
    ),
    TargetField(
        "description", _("Description"), FieldType.TEXT, max_length=255,
        synonyms=(*DESCRIPTION_SYNONYMS, "purpose", "supplier", "доставчик", "основание"),
    ),
    CURRENCY_FIELD,
)

REVIEWS_FIELDS = (
    TargetField(
        "rating", _("Rating"), FieldType.INTEGER, required=True,
        synonyms=("rating", "score", "stars", "grade", "оценка", "рейтинг", "звезди", "точки"),
    ),
    TargetField(
        "review_date", _("Review date"), FieldType.DATE, required=True,
        synonyms=(
            *DATE_SYNONYMS, "review date", "posted on", "created", "дата на отзива", "дата на отзив",
            "публикуван",
        ),
    ),
    TargetField(
        "review_text", _("Review text"), FieldType.TEXT,
        synonyms=(
            "review", "review text", "text", "comment", "comments", "feedback", "message", "opinion",
            "отзив", "текст", "текст на отзива", "коментар", "мнение", "съобщение",
        ),
    ),
)

PRODUCTS_FIELDS = (
    TargetField(
        "name", _("Name"), FieldType.TEXT, required=True, max_length=200,
        synonyms=(
            "name", "product", "product name", "item", "item name", "title", "article",
            "име", "продукт", "име на продукт", "име на продукта", "наименование", "артикул",
            "стока", "услуга",
        ),
    ),
    TargetField(
        "selling_price", _("Selling price"), FieldType.DECIMAL, required=True,
        synonyms=(
            "price", "selling price", "sale price", "retail price", "unit price",
            "цена", "продажна цена", "цена на дребно", "единична цена",
        ),
    ),
    TargetField(
        "unit_cost", _("Unit cost"), FieldType.DECIMAL,
        synonyms=(
            "cost", "unit cost", "cost price", "purchase price", "cogs",
            "себестойност", "доставна цена", "покупна цена", "разход за брой",
        ),
    ),
    TargetField("category", _("Category"), FieldType.TEXT, max_length=100, synonyms=CATEGORY_SYNONYMS),
    TargetField("description", _("Description"), FieldType.TEXT, synonyms=DESCRIPTION_SYNONYMS),
    TargetField(
        "is_active", _("Active"), FieldType.BOOLEAN,
        synonyms=("active", "is active", "enabled", "status", "available", "активен", "активно",
                  "статус", "наличен", "наличност"),
    ),
    CURRENCY_FIELD,
)

FIELDS_BY_DATA_TYPE: dict[str, tuple[TargetField, ...]] = {
    "sales": SALES_FIELDS,
    "expenses": EXPENSES_FIELDS,
    "reviews": REVIEWS_FIELDS,
    "products": PRODUCTS_FIELDS,
}


def get_fields(data_type: str) -> tuple[TargetField, ...]:
    return FIELDS_BY_DATA_TYPE[data_type]


def field_names(data_type: str) -> list[str]:
    return [field.name for field in get_fields(data_type)]
