"""
Откриване на дубликати при импорт (стъпка 10).

Три нива:
  1. Същият файл (по SHA-256) вече е импортиран успешно в бизнеса —
     предупреждение за целия файл; потвърждаването изисква allow_duplicate_file.
  2. Ред, който съвпада със съществуващ запис в базата — статус "duplicate"
     (по подразбиране не се записва, вж. ImportOptions.skip_duplicates).
  3. Повтарящ се ред в самия файл — само предупреждение: две еднакви
     продажби в един ден са напълно възможни. Изключение — продуктите:
     името е уникално, затова повторението е грешка.

Ключът за сравнение е по стойностите след валидацията (закръглени суми,
дата с часова зона), така че "2,50" и "2.5" са едно и също.
"""
from apps.data_import.models import ImportBatch, ImportStatus
from apps.expenses.models import Expense
from apps.products.models import Product
from apps.reviews.models import Review
from apps.sales.models import Sale


def normalize_text(value) -> str:
    """Текст за сравнение: без разлика в главни/малки букви и излишни интервали."""
    return " ".join((value or "").split()).casefold()


def find_duplicate_file(batch) -> ImportBatch | None:
    """Завършен импорт на същия файл в същия бизнес (без самия batch)."""
    return (
        ImportBatch.objects.filter(
            business_id=batch.business_id, sha256=batch.sha256, status=ImportStatus.COMPLETED
        )
        .exclude(pk=batch.pk)
        .order_by("-completed_at", "-id")
        .first()
    )


# --- Ключове по вид данни ---


def sale_key(product_ref, values) -> tuple:
    return (product_ref, values["sold_at"], values["quantity"], values["unit_price"])


def expense_key(values) -> tuple:
    return (values["expense_date"], values["amount"], values["category"], normalize_text(values["description"]))


def review_key(values) -> tuple:
    return (values["review_date"], values["rating"], normalize_text(values["review_text"]))


# --- Съществуващи записи в базата (една заявка за целия период на файла) ---


def _date_range(values: list, field: str):
    dates = [v[field] for v in values if v.get(field) is not None]
    return (min(dates), max(dates)) if dates else None


def existing_sale_keys(business, rows: list[dict]) -> set:
    period = _date_range(rows, "sold_at")
    if period is None:
        return set()
    queryset = Sale.objects.filter(business=business, sold_at__range=period).values_list(
        "product_id", "sold_at", "quantity", "unit_price"
    )
    return set(queryset)


def existing_expense_keys(business, rows: list[dict]) -> set:
    period = _date_range(rows, "expense_date")
    if period is None:
        return set()
    queryset = Expense.objects.filter(business=business, expense_date__range=period).values_list(
        "expense_date", "amount", "category", "description"
    )
    return {(d, amount, category, normalize_text(text)) for d, amount, category, text in queryset}


def existing_review_keys(business, rows: list[dict]) -> set:
    period = _date_range(rows, "review_date")
    if period is None:
        return set()
    queryset = Review.objects.filter(business=business, review_date__range=period).values_list(
        "review_date", "rating", "review_text"
    )
    return {(d, rating, normalize_text(text)) for d, rating, text in queryset}


def existing_products(business) -> dict:
    """{нормализирано име: Product} за всички продукти на бизнеса."""
    return {normalize_text(p.name): p for p in Product.objects.filter(business=business)}

