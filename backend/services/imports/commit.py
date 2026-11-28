"""
Потвърждаване на импорта: запис на валидираните редове в базата (стъпка 10).

Всичко е в една транзакция: или се записват всички редове за запис, или
нито един. ImportBatch се заключва (SELECT ... FOR UPDATE), така че две
едновременни потвърждавания не могат да запишат данните два пъти.

Файлът се валидира отново вътре в транзакцията — между "validate" и
"confirm" някой може да е изтрил продукт или да е добавил същите записи.
"""
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import DataSource
from apps.data_import.models import ImportBatch, ImportDataType, ImportStatus
from apps.expenses.models import Expense
from apps.products.models import Product
from apps.reviews.models import Review
from apps.sales.models import Sale, compute_total
from services.imports.validation import ImportOptions, RowResult, ValidationResult, validate_batch

BULK_BATCH_SIZE = 1000


class ImportConflict(Exception):
    """Импортът не е в състояние, в което може да се потвърди (→ 409)."""

    def __init__(self, message):
        super().__init__(str(message))
        self.message = message


class ImportBlocked(Exception):
    """Валидацията не позволява запис с избраните опции (→ 400 с отчета)."""

    def __init__(self, result: ValidationResult):
        super().__init__(", ".join(result.blocking()))
        self.result = result


@dataclass
class CommitResult:
    batch: ImportBatch
    validation: ValidationResult
    imported: int
    rejected: int
    skipped: int
    created_products: int


def _sale(batch, result: RowResult, products: dict) -> Sale:
    values = result.values
    product = result.product or products[result.new_product_key]
    return Sale(
        business_id=batch.business_id,
        product=product,
        quantity=values["quantity"],
        unit_price=values["unit_price"],
        # bulk_create() не вика Sale.save() — сумата се изчислява тук.
        total_amount=compute_total(values["quantity"], values["unit_price"]),
        sold_at=values["sold_at"],
        source=DataSource.IMPORT,
        import_batch=batch,
    )


def _expense(batch, result: RowResult, _products) -> Expense:
    values = result.values
    return Expense(
        business_id=batch.business_id,
        category=values["category"],
        description=values["description"],
        amount=values["amount"],
        expense_date=values["expense_date"],
        source=DataSource.IMPORT,
        import_batch=batch,
    )


def _review(batch, result: RowResult, _products) -> Review:
    values = result.values
    return Review(
        business_id=batch.business_id,
        rating=values["rating"],
        review_text=values["review_text"],
        review_date=values["review_date"],
        source=DataSource.IMPORT,
        import_batch=batch,
    )


def _product(batch, result: RowResult, _products) -> Product:
    values = result.values
    return Product(
        business_id=batch.business_id,
        name=values["name"],
        description=values["description"],
        category=values["category"],
        selling_price=values["selling_price"],
        unit_cost=values.get("unit_cost"),
        is_active=values["is_active"],
        source=DataSource.IMPORT,
        import_batch=batch,
    )


BUILDERS = {
    ImportDataType.SALES: (Sale, _sale),
    ImportDataType.EXPENSES: (Expense, _expense),
    ImportDataType.REVIEWS: (Review, _review),
    ImportDataType.PRODUCTS: (Product, _product),
}


def _create_missing_products(batch, validation: ValidationResult) -> dict:
    """Нови продукти от продажбите: {ключ: Product}. Само за използваните в записваните редове."""
    used = {r.new_product_key for r in validation.importable_rows() if r.new_product_key}
    products = [
        Product(
            business_id=batch.business_id,
            name=entry["name"],
            selling_price=entry["selling_price"],
            source=DataSource.IMPORT,
            import_batch=batch,
        )
        for key, entry in validation.new_products.items()
        if key in used
    ]
    created = Product.objects.bulk_create(products, batch_size=BULK_BATCH_SIZE)
    keys = [key for key in validation.new_products if key in used]
    return dict(zip(keys, created))


def confirm_import(batch_id: int, options: ImportOptions) -> CommitResult:
    """
    Записва импорта. Хвърля ImportConflict (статус/данните са се променили),
    ImportBlocked (грешки с тези опции), ImportFileError/OSError (файлът не се чете).
    """
    try:
        with transaction.atomic():
            batch = ImportBatch.objects.select_for_update().select_related("business").get(pk=batch_id)
            if batch.status != ImportStatus.VALIDATED:
                raise ImportConflict(
                    _("Only a validated import can be confirmed. Current status: “%(status)s”.")
                    % {"status": batch.get_status_display()}
                )

            validation = validate_batch(batch, options)
            if validation.blocking():
                raise ImportBlocked(validation)

            products = {}
            if batch.data_type == ImportDataType.SALES:
                products = _create_missing_products(batch, validation)
            model, build = BUILDERS[batch.data_type]
            rows = validation.importable_rows()
            model.objects.bulk_create([build(batch, r, products) for r in rows], batch_size=BULK_BATCH_SIZE)

            summary = validation.summary()
            report = validation.report()
            report["result"] = {
                "imported": len(rows),
                "rejected": summary["will_reject"],
                "skipped": summary["will_skip"],
                "created_products": len(products),
            }
            batch.status = ImportStatus.COMPLETED
            batch.imported_records = len(rows)
            batch.rejected_records = summary["will_reject"]
            batch.validation_report = report
            batch.completed_at = timezone.now()
            batch.error_message = ""
            batch.save(update_fields=[
                "status", "imported_records", "rejected_records", "validation_report",
                "completed_at", "error_message", "updated_at",
            ])
    except IntegrityError:
        # Напр. същият продукт е създаден ръчно в същия момент — нищо не е записано.
        raise ImportConflict(_("The data changed while the import was being saved. Validate the import again."))

    return CommitResult(
        batch=batch,
        validation=validation,
        imported=len(rows),
        rejected=summary["will_reject"],
        skipped=summary["will_skip"],
        created_products=len(products),
    )


def mark_failed(batch_id: int, message) -> None:
    """Импортът не може да продължи (напр. файлът липсва на диска)."""
    ImportBatch.objects.filter(pk=batch_id).exclude(status=ImportStatus.COMPLETED).update(
        status=ImportStatus.FAILED, error_message=str(message), updated_at=timezone.now()
    )
