"""
Валидация на импорта преди запис (стъпка 10).

Файлът се чете ред по ред; всеки ред минава през:
  1. базовото привеждане от coercion.py (число, дата, текст);
  2. валутата на реда (currency.py) и превръщане BGN ↔ EUR;
  3. бизнес правилата за вида данни (диапазони, дати, продукт, категория);
  4. дубликати (duplicates.py) — след като са прочетени всички редове.

Статус на реда:
  valid     — ще се запише;
  warning   — ще се запише, но има забележки (закръгляне, превърната валута...);
  zero      — количество/сума = 0: изрична нула, не липсващи данни. Не се записва
              (моделите изискват > 0), но денят се брои за "с данни";
  duplicate — съвпада със съществуващ запис (по подразбиране не се записва);
  error     — не може да се запише.

Празна клетка в задължително поле е "required" (липсват данни) — това не е нула.

Нищо не се записва тук — записът е в commit.py, който вика същата валидация
отново в транзакция (данните може да са се променили между двете стъпки).
"""
from collections import defaultdict
from dataclasses import dataclass, field as dataclass_field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.data_import.models import ImportDataType
from apps.expenses.models import ExpenseCategory
from apps.sales.models import compute_total
from services.imports import duplicates
from services.imports.categories import match_expense_category
from services.imports.coercion import coerce_value, merge_sale_time, to_json
from services.imports.currency import can_convert, convert, currency_in_cell, parse_currency
from services.imports.fields import get_fields
from services.imports.mapping import clean_mapping
from services.imports.readers import iter_rows

CENT = Decimal("0.01")
QUANTITY_STEP = Decimal("0.001")
# Граници от моделите: MONEY = 12 цифри, 2 след запетаята; quantity = 12 цифри, 3 след запетаята.
MAX_MONEY = Decimal("9999999999.99")
MAX_QUANTITY = Decimal("999999999.999")
# Дати преди 2000 г. почти сигурно са грешка във файла (напр. 01.01.1900 от Excel).
MIN_DATE = date(2000, 1, 1)
# Полета от файла, които помагат при проверката, но не са полета на модела.
HELPER_FIELDS = {"currency", "sold_time"}
# Допуск за бъдещи дати: часовите зони и записи "за утре" (напр. платен наем).
MAX_FUTURE_DAYS = 1
# Максимален брой периоди без продажби в отчета.
MAX_GAPS_IN_REPORT = 50

NON_FIELD = "non_field_errors"


class RowStatus:
    VALID = "valid"
    WARNING = "warning"
    ZERO = "zero"
    DUPLICATE = "duplicate"
    ERROR = "error"


@dataclass(frozen=True)
class ImportOptions:
    """Избор на потребителя при валидация/потвърждаване (вж. ImportOptionsSerializer)."""

    # Ред с грешка не спира импорта, а се брои в rejected_records.
    skip_invalid_rows: bool = False
    # Редовете, които вече ги има в базата, не се записват повторно.
    skip_duplicates: bool = True
    # Непознат продукт в продажбите се създава (цената е от файла).
    create_missing_products: bool = False
    # Позволява повторен импорт на файл, който вече е импортиран успешно.
    allow_duplicate_file: bool = False

    def as_dict(self) -> dict:
        return {
            "skip_invalid_rows": self.skip_invalid_rows,
            "skip_duplicates": self.skip_duplicates,
            "create_missing_products": self.create_missing_products,
            "allow_duplicate_file": self.allow_duplicate_file,
        }


@dataclass(frozen=True)
class Issue:
    code: str
    message: object  # преводим текст
    params: dict | None = None  # допълнителни данни за frontend (без лични данни)

    def as_dict(self) -> dict:
        result = {"code": self.code, "message": str(self.message)}
        if self.params:
            result.update({key: to_json(value) for key, value in self.params.items()})
        return result


@dataclass
class RowResult:
    row: int
    values: dict = dataclass_field(default_factory=dict)
    errors: dict = dataclass_field(default_factory=dict)
    warnings: dict = dataclass_field(default_factory=dict)
    zero: bool = False
    duplicate: bool = False
    # Валута на сумите в реда, когато е различна от тази на бизнеса (и е превърната).
    converted_from: str | None = None
    # Продажби: съществуващ Product или ключ на продукт, който ще бъде създаден.
    product: object = None
    new_product_key: str | None = None

    def error(self, field: str, issue: Issue) -> None:
        self.errors.setdefault(field, []).append(issue)

    def warn(self, field: str, issue: Issue) -> None:
        self.warnings.setdefault(field, []).append(issue)

    @property
    def status(self) -> str:
        if self.errors:
            return RowStatus.ERROR
        if self.zero:
            return RowStatus.ZERO
        if self.duplicate:
            return RowStatus.DUPLICATE
        if self.warnings:
            return RowStatus.WARNING
        return RowStatus.VALID

    def as_dict(self) -> dict:
        return {
            "row": self.row,
            "status": self.status,
            "errors": {name: [i.as_dict() for i in issues] for name, issues in self.errors.items()},
            "warnings": {name: [i.as_dict() for i in issues] for name, issues in self.warnings.items()},
        }


# --- Съобщения ---

NEGATIVE = Issue("negative_value", _("The value cannot be negative."))
OUT_OF_RANGE_NUMBER = Issue("out_of_range", _("The value is too large."))
ROUNDED_MONEY = Issue("rounded", _("The amount was rounded to 2 decimal places."))
ROUNDED_QUANTITY = Issue("rounded", _("The quantity was rounded to 3 decimal places."))
FUTURE_DATE = Issue("future_date", _("The date is in the future."))
DATE_TOO_OLD = Issue("date_too_old", _("The date is before 01.01.2000."))
RATING_RANGE = Issue("out_of_range", _("The rating must be a whole number from 1 to 5."))
INVALID_CURRENCY = Issue("invalid_currency", _("Unknown currency."))
CURRENCY_CONFLICT = Issue("currency_conflict", _("The row contains amounts in different currencies."))
UNKNOWN_PRODUCT = Issue("unknown_product", _("There is no product with this name in the business."))
UNKNOWN_PRODUCT_NO_PRICE = Issue(
    "unknown_product",
    _("There is no product with this name in the business, and the file has no price to create it."),
)
PRODUCT_WILL_BE_CREATED = Issue("product_will_be_created", _("A new product will be created."))
INACTIVE_PRODUCT = Issue("inactive_product", _("The product is inactive."))
PRODUCT_EXISTS = Issue(
    "product_exists", _("A product with this name already exists. The row will be skipped.")
)
DUPLICATE_EXISTING = Issue("duplicate_existing", _("The same record already exists."))
UNIT_PRICE_DERIVED = Issue(
    "rounded", _("The unit price was calculated from the total amount and rounded.")
)


def currency_mismatch(currency: str, business_currency: str) -> Issue:
    return Issue(
        "currency_mismatch",
        _("The amount is in %(currency)s, but the business currency is %(business)s.")
        % {"currency": currency, "business": business_currency},
        {"currency": currency, "business_currency": business_currency},
    )


def converted_currency(source: str, target: str) -> Issue:
    return Issue(
        "converted_currency",
        _("The amounts were converted from %(source)s to %(target)s at the fixed rate 1 EUR = 1.95583 BGN.")
        % {"source": source, "target": target},
        {"from": source, "to": target},
    )


def total_mismatch(expected: Decimal) -> Issue:
    return Issue(
        "total_mismatch",
        _("The total amount does not match quantity × unit price (%(expected)s). "
          "The calculated amount will be used.") % {"expected": expected},
        {"expected": expected},
    )


def duplicate_in_file(first_row: int, is_error: bool = False) -> Issue:
    message = (
        _("The same name is already on row %(row)s.") if is_error
        else _("The same record is already on row %(row)s.")
    ) % {"row": first_row}
    return Issue("duplicate_in_file", message, {"first_row": first_row})


def unknown_category(text: str) -> Issue:
    return Issue(
        "unknown_category",
        _("Unknown category. The expense will be saved as “Other”."),
        {"value": text[:100]},
    )


# --- Валидатори по вид данни ---


class BaseValidator:
    data_type: str = ""
    # Полета със суми: проверка на знака, валута, закръгляне до цент.
    money_fields: tuple[str, ...] = ()

    def __init__(self, batch, options: ImportOptions):
        self.batch = batch
        self.business = batch.business
        self.options = options
        self.fields = get_fields(self.data_type)
        self.today = timezone.localdate()
        self.file_warnings: list[dict] = []
        self.rows: list[RowResult] = []

    # Ред по ред

    def add_row(self, line_number: int, raw: dict) -> None:
        result = RowResult(row=line_number)
        for target in self.fields:
            value, error = coerce_value(raw.get(target.name), target)
            result.values[target.name] = value
            if error:
                result.error(target.name, Issue(error.code, error.message))
        self.check_currency(result, raw)
        self.check_row(result)
        self.rows.append(result)

    def check_row(self, result: RowResult) -> None:
        raise NotImplementedError

    def check_currency(self, result: RowResult, raw: dict) -> None:
        if not self.money_fields:
            return
        found = set()
        if result.values.get("currency"):
            code = parse_currency(result.values["currency"])
            if code is None:
                result.error("currency", INVALID_CURRENCY)
                return
            found.add(code)
        for name in self.money_fields:
            code = currency_in_cell(raw.get(name))
            if code:
                found.add(code)
        if len(found) > 1:
            result.error("currency", CURRENCY_CONFLICT)
            return
        if not found:
            return
        code = found.pop()
        target = self.business.currency
        if code == target:
            return
        if can_convert(code, target):
            result.converted_from = code
            result.warn("currency", converted_currency(code, target))
        else:
            result.error("currency", currency_mismatch(code, target))

    def check_money(self, result: RowResult, name: str) -> Decimal | None:
        value = result.values.get(name)
        if value is None:
            return None
        if value < 0:
            result.error(name, NEGATIVE)
            result.values[name] = None
            return None
        if result.converted_from:
            value = convert(value, result.converted_from, self.business.currency)
        rounded = value.quantize(CENT, rounding=ROUND_HALF_UP)
        if rounded != value:
            result.warn(name, ROUNDED_MONEY)
        if rounded > MAX_MONEY:
            result.error(name, OUT_OF_RANGE_NUMBER)
            result.values[name] = None
            return None
        result.values[name] = rounded
        return rounded

    def check_date(self, result: RowResult, name: str) -> None:
        value = result.values.get(name)
        if value is None:
            return
        local = timezone.localtime(value).date() if isinstance(value, datetime) else value
        if local > self.today + timedelta(days=MAX_FUTURE_DAYS):
            result.error(name, FUTURE_DATE)
        elif local < MIN_DATE:
            result.error(name, DATE_TOO_OLD)

    # След всички редове

    def finish(self) -> None:
        duplicate_file = duplicates.find_duplicate_file(self.batch)
        if duplicate_file is not None:
            self.file_warnings.append({
                "code": "duplicate_file",
                "message": str(_("This file has already been imported.")),
                "import_id": duplicate_file.pk,
                "file_name": duplicate_file.file_name,
                "completed_at": to_json(duplicate_file.completed_at),
            })
        self.resolve()
        self.mark_duplicates()

    def resolve(self) -> None:
        """Връзки с други записи (продукт за продажбите) — преди проверката за дубликати."""

    def candidates(self) -> list[RowResult]:
        """Редовете, които биха били записани (без грешки и без нули)."""
        return [r for r in self.rows if not r.errors and not r.zero]

    def row_key(self, result: RowResult):
        raise NotImplementedError

    def existing_keys(self, rows: list[RowResult]) -> set:
        raise NotImplementedError

    def mark_duplicates(self) -> None:
        rows = self.candidates()
        existing = self.existing_keys(rows)
        first_seen: dict = {}
        for result in rows:
            key = self.row_key(result)
            if key in existing:
                result.duplicate = True
                result.warn(NON_FIELD, DUPLICATE_EXISTING)
            if key in first_seen:
                result.warn(NON_FIELD, duplicate_in_file(first_seen[key]))
            else:
                first_seen[key] = result.row

    def build_values(self, result: RowResult) -> dict:
        """Стойностите за модела (без помощните полета като currency и sold_time)."""
        return {name: value for name, value in result.values.items() if name not in HELPER_FIELDS}


class SalesValidator(BaseValidator):
    data_type = ImportDataType.SALES
    money_fields = ("unit_price", "total_amount")

    def check_row(self, result: RowResult) -> None:
        values = result.values
        merge_sale_time(values)
        self.check_date(result, "sold_at")

        quantity = values.get("quantity")
        if quantity is not None:
            if quantity < 0:
                result.error("quantity", NEGATIVE)
                quantity = values["quantity"] = None
            elif quantity == 0:
                result.zero = True
            else:
                rounded = quantity.quantize(QUANTITY_STEP, rounding=ROUND_HALF_UP)
                if rounded != quantity:
                    result.warn("quantity", ROUNDED_QUANTITY)
                if rounded > MAX_QUANTITY:
                    result.error("quantity", OUT_OF_RANGE_NUMBER)
                    rounded = None
                quantity = values["quantity"] = rounded

        unit_price = self.check_money(result, "unit_price")
        total = self.check_money(result, "total_amount")
        if not quantity:
            return
        if unit_price is not None and total is not None:
            expected = compute_total(quantity, unit_price)
            if abs(expected - total) > CENT:
                result.warn("total_amount", total_mismatch(expected))
        elif unit_price is None and total is not None:
            derived = (total / quantity).quantize(CENT, rounding=ROUND_HALF_UP)
            if compute_total(quantity, derived) != total:
                result.warn("unit_price", UNIT_PRICE_DERIVED)
            values["unit_price"] = derived

    def resolve(self) -> None:
        products = duplicates.existing_products(self.business)
        # Непознати продукти: {ключ: {"name", "rows", "price"}} по реда на първата поява.
        unknown: dict[str, dict] = {}
        pending: list[tuple[RowResult, str]] = []
        for result in self.rows:
            name = result.values.get("product")
            if not name or result.zero:
                continue
            key = duplicates.normalize_text(name)
            product = products.get(key)
            if product is not None:
                result.product = product
                if not product.is_active:
                    result.warn("product", INACTIVE_PRODUCT)
                if result.values.get("unit_price") is None:
                    result.values["unit_price"] = product.selling_price
                continue
            entry = unknown.setdefault(key, {"name": " ".join(name.split()), "rows": 0, "price": None})
            entry["rows"] += 1
            if entry["price"] is None and result.values.get("unit_price") is not None:
                entry["price"] = result.values["unit_price"]
            pending.append((result, key))

        for result, key in pending:
            entry = unknown[key]
            if entry["price"] is None:
                result.error("product", UNKNOWN_PRODUCT_NO_PRICE)
            elif self.options.create_missing_products:
                result.new_product_key = key
                result.warn("product", PRODUCT_WILL_BE_CREATED)
                if result.values.get("unit_price") is None:
                    result.values["unit_price"] = entry["price"]
            else:
                result.error("product", UNKNOWN_PRODUCT)

        self.unknown_products = [
            {"name": e["name"], "rows": e["rows"], "can_create": e["price"] is not None}
            for e in unknown.values()
        ]
        self.new_products = {
            key: {"name": e["name"], "selling_price": e["price"]}
            for key, e in unknown.items()
            if self.options.create_missing_products and e["price"] is not None
        }

    def product_ref(self, result: RowResult):
        return result.product.pk if result.product is not None else ("new", result.new_product_key)

    def row_key(self, result: RowResult):
        return duplicates.sale_key(self.product_ref(result), result.values)

    def existing_keys(self, rows: list[RowResult]) -> set:
        return duplicates.existing_sale_keys(self.business, [r.values for r in rows if r.product is not None])

    def finish(self) -> None:
        super().finish()
        self.find_gaps()

    def find_gaps(self) -> None:
        """
        Периоди без нито един ред в файла (от IMPORT_SALES_GAP_MIN_DAYS дни нагоре).
        Ред с количество 0 е "данни за нула" — денят не е празен.
        """
        days = sorted({
            timezone.localtime(r.values["sold_at"]).date()
            for r in self.rows
            if r.values.get("sold_at") is not None and not r.errors
        })
        min_days = settings.IMPORT_SALES_GAP_MIN_DAYS
        gaps = []
        for previous, current in zip(days, days[1:]):
            missing = (current - previous).days - 1
            if missing >= min_days:
                gaps.append({
                    "start": previous + timedelta(days=1),
                    "end": current - timedelta(days=1),
                    "days": missing,
                })
        if gaps:
            self.file_warnings.append({
                "code": "sales_gap",
                "message": str(_("Some periods in the file have no sales data. "
                                 "Check that the file is complete — days without sales "
                                 "can be entered as rows with quantity 0.")),
                "gaps": [{**g, "start": g["start"].isoformat(), "end": g["end"].isoformat()}
                         for g in gaps[:MAX_GAPS_IN_REPORT]],
                "gaps_truncated": len(gaps) > MAX_GAPS_IN_REPORT,
            })


class ExpensesValidator(BaseValidator):
    data_type = ImportDataType.EXPENSES
    money_fields = ("amount",)

    def check_row(self, result: RowResult) -> None:
        values = result.values
        self.check_date(result, "expense_date")
        if values.get("amount") is not None and values["amount"] == 0:
            result.zero = True
        else:
            self.check_money(result, "amount")

        text = values.get("category")
        values["description"] = values.get("description") or ""
        if not text:
            values["category"] = ExpenseCategory.OTHER
            return
        category = match_expense_category(text)
        if category is None:
            result.warn("category", unknown_category(text))
            category = ExpenseCategory.OTHER
            # Оригиналната категория не се губи — отива в описанието, ако то е празно.
            if not values["description"]:
                values["description"] = text[:255]
        values["category"] = category

    def row_key(self, result: RowResult):
        return duplicates.expense_key(result.values)

    def existing_keys(self, rows: list[RowResult]) -> set:
        return duplicates.existing_expense_keys(self.business, [r.values for r in rows])


class ReviewsValidator(BaseValidator):
    data_type = ImportDataType.REVIEWS

    def check_row(self, result: RowResult) -> None:
        values = result.values
        self.check_date(result, "review_date")
        rating = values.get("rating")
        if rating is not None and not 1 <= rating <= 5:
            result.error("rating", RATING_RANGE)
            values["rating"] = None
        values["review_text"] = values.get("review_text") or ""

    def row_key(self, result: RowResult):
        return duplicates.review_key(result.values)

    def existing_keys(self, rows: list[RowResult]) -> set:
        return duplicates.existing_review_keys(self.business, [r.values for r in rows])


class ProductsValidator(BaseValidator):
    data_type = ImportDataType.PRODUCTS
    money_fields = ("selling_price", "unit_cost")

    def check_row(self, result: RowResult) -> None:
        values = result.values
        # Цена 0 е позволена (безплатен продукт/мостра) — не е "нула" като при продажбите.
        self.check_money(result, "selling_price")
        self.check_money(result, "unit_cost")
        if values.get("name"):
            values["name"] = " ".join(values["name"].split())
        values["category"] = values.get("category") or ""
        values["description"] = values.get("description") or ""
        if values.get("is_active") is None:
            values["is_active"] = True

    def row_key(self, result: RowResult):
        return duplicates.normalize_text(result.values["name"])

    def mark_duplicates(self) -> None:
        # Името е уникално в бизнеса: съществуващ продукт се пропуска (не се презаписва),
        # а повторено име в самия файл е грешка — първият ред печели.
        existing = duplicates.existing_products(self.business)
        first_seen: dict = {}
        for result in self.candidates():
            key = self.row_key(result)
            if key in first_seen:
                result.error("name", duplicate_in_file(first_seen[key], is_error=True))
                continue
            first_seen[key] = result.row
            if key in existing:
                result.duplicate = True
                result.warn("name", PRODUCT_EXISTS)


VALIDATORS = {
    ImportDataType.SALES: SalesValidator,
    ImportDataType.EXPENSES: ExpensesValidator,
    ImportDataType.REVIEWS: ReviewsValidator,
    ImportDataType.PRODUCTS: ProductsValidator,
}


# --- Резултат ---


@dataclass
class ValidationResult:
    data_type: str
    options: ImportOptions
    rows: list[RowResult]
    file_warnings: list[dict]
    unknown_products: list[dict] = dataclass_field(default_factory=list)
    new_products: dict = dataclass_field(default_factory=dict)

    def counts(self) -> dict:
        counts = defaultdict(int)
        for result in self.rows:
            counts[result.status] += 1
        return counts

    def will_import(self, result: RowResult) -> bool:
        status = result.status
        if status in (RowStatus.VALID, RowStatus.WARNING):
            return True
        # Съществуващ продукт никога не се презаписва; другите дубликати — по избор.
        return (
            status == RowStatus.DUPLICATE
            and not self.options.skip_duplicates
            and self.data_type != ImportDataType.PRODUCTS
        )

    def importable_rows(self) -> list[RowResult]:
        return [r for r in self.rows if self.will_import(r)]

    @property
    def duplicate_file(self) -> dict | None:
        return next((w for w in self.file_warnings if w["code"] == "duplicate_file"), None)

    def blocking(self) -> list[str]:
        """Причини, поради които импортът не може да бъде потвърден с тези опции."""
        reasons = []
        if self.counts()[RowStatus.ERROR] and not self.options.skip_invalid_rows:
            reasons.append("has_errors")
        if self.duplicate_file and not self.options.allow_duplicate_file:
            reasons.append("duplicate_file")
        if not self.importable_rows():
            reasons.append("nothing_to_import")
        return reasons

    def summary(self) -> dict:
        counts = self.counts()
        will_import = len(self.importable_rows())
        blocking = self.blocking()
        return {
            "total_rows": len(self.rows),
            "valid_rows": counts[RowStatus.VALID],
            "warning_rows": counts[RowStatus.WARNING],
            "error_rows": counts[RowStatus.ERROR],
            "zero_rows": counts[RowStatus.ZERO],
            "duplicate_rows": counts[RowStatus.DUPLICATE],
            "will_import": will_import,
            "will_reject": counts[RowStatus.ERROR],
            "will_skip": len(self.rows) - will_import - counts[RowStatus.ERROR],
            "new_products": len(self.new_products),
            "can_confirm": not blocking,
            "blocking": blocking,
        }

    def report(self, max_rows: int | None = None) -> dict:
        """Отчет за API и за ImportBatch.validation_report (само редовете със забележки)."""
        max_rows = max_rows or settings.IMPORT_REPORT_MAX_ROWS
        flagged = [r for r in self.rows if r.status != RowStatus.VALID]
        report = {
            "validated_at": timezone.now().isoformat(),
            "options": self.options.as_dict(),
            "summary": self.summary(),
            "file_warnings": self.file_warnings,
            "rows": [r.as_dict() for r in flagged[:max_rows]],
            "rows_truncated": len(flagged) > max_rows,
        }
        if self.data_type == ImportDataType.SALES:
            report["unknown_products"] = self.unknown_products
        return report


def validate_batch(batch, options: ImportOptions | None = None) -> ValidationResult:
    """
    Валидира целия файл на batch при текущото съпоставяне.
    Съпоставянето трябва да е валидно (вж. mapping.mapping_errors).
    Хвърля ImportFileError/OSError, ако файлът не може да се прочете.
    """
    options = options or ImportOptions()
    validator = VALIDATORS[batch.data_type](batch, options)
    mapping = clean_mapping(batch.data_type, batch.column_mapping)
    index = {name: position for position, name in enumerate(batch.columns)}
    positions = {name: index[column] for name, column in mapping.items() if column}

    with batch.file.open("rb") as fileobj:
        rows = iter_rows(fileobj, batch.file_type)
        try:
            next(rows, None)  # заглавен ред
            for line_number, raw in rows:
                values = {name: (raw[p] if p < len(raw) else None) for name, p in positions.items()}
                validator.add_row(line_number, values)
        finally:
            rows.close()

    validator.finish()
    return ValidationResult(
        data_type=batch.data_type,
        options=options,
        rows=validator.rows,
        file_warnings=validator.file_warnings,
        unknown_products=getattr(validator, "unknown_products", []),
        new_products=getattr(validator, "new_products", {}),
    )
