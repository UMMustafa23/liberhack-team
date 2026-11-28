import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business


class PrivateImportStorage(FileSystemStorage):
    """
    Хранилище за качените файлове — извън MEDIA_ROOT и без публичен URL.
    Файловете се четат само от сървъра (през ImportBatch.file.open()).
    """

    # Папката се чете от settings при всяко ползване (а не веднъж при старта),
    # за да работи override_settings(IMPORT_STORAGE_ROOT=...) в тестовете.
    @property
    def base_location(self):
        return self._value_or_setting(self._location, settings.IMPORT_STORAGE_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise NotImplementedError("Файловете за импорт нямат публичен URL.")


def import_storage():
    # Callable: пътят се взима от settings при зареждане, а не се записва в миграцията.
    return PrivateImportStorage()


def import_upload_to(instance, filename):
    # Оригиналното име се пази в file_name; на диска — случайно име, без данни от клиента.
    return f"imports/{instance.business_id}/{uuid.uuid4().hex}.{instance.file_type}"


class ImportDataType(models.TextChoices):
    """Какви данни съдържа файлът — определя целевите полета при съпоставянето (стъпка 9)."""

    SALES = "sales", _("Sales")
    EXPENSES = "expenses", _("Expenses")
    REVIEWS = "reviews", _("Reviews")
    PRODUCTS = "products", _("Products")


class ImportFileType(models.TextChoices):
    CSV = "csv", "CSV"
    XLSX = "xlsx", "XLSX"


class ImportStatus(models.TextChoices):
    # Файлът е качен и проверен, заглавията са прочетени (стъпка 8).
    UPLOADED = "uploaded", _("Uploaded")
    # Колоните са съпоставени с полетата (стъпка 9).
    MAPPED = "mapped", _("Mapped")
    # Редовете са валидирани, има отчет за грешки (стъпка 10).
    VALIDATED = "validated", _("Validated")
    # Данните са записани в базата (стъпка 10).
    COMPLETED = "completed", _("Completed")
    # Обработката е прекъсната с грешка.
    FAILED = "failed", _("Failed")


class ImportBatch(models.Model):
    """
    Един качен файл за импорт и състоянието на обработката му.

    Самият файл е в частното хранилище (IMPORT_STORAGE_ROOT) и се изтрива
    заедно със записа (вж. signals.py) — и при изтриване на бизнеса.
    """

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="import_batches",
        verbose_name=_("business"),
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="import_batches",
        verbose_name=_("uploaded by"),
    )
    data_type = models.CharField(_("data type"), max_length=16, choices=ImportDataType.choices)
    file = models.FileField(
        _("file"), storage=import_storage, upload_to=import_upload_to, max_length=255
    )
    file_name = models.CharField(_("file name"), max_length=255)
    file_type = models.CharField(_("file type"), max_length=8, choices=ImportFileType.choices)
    file_size = models.PositiveBigIntegerField(_("file size (bytes)"))
    # За откриване на повторно качен същия файл (стъпка 10).
    sha256 = models.CharField(_("SHA-256"), max_length=64)
    status = models.CharField(
        _("status"), max_length=16, choices=ImportStatus.choices, default=ImportStatus.UPLOADED
    )
    columns = models.JSONField(_("columns"), default=list, blank=True)
    # {поле: име на колона | null} — вж. services/imports/mapping.py. При качване се попълва
    # автоматично (предложение); статус MAPPED означава, че потребителят го е потвърдил.
    column_mapping = models.JSONField(_("column mapping"), default=dict, blank=True)
    row_count = models.PositiveIntegerField(_("data rows"), default=0)
    imported_records = models.PositiveIntegerField(_("imported records"), default=0)
    rejected_records = models.PositiveIntegerField(_("rejected records"), default=0)
    error_message = models.TextField(_("error message"), blank=True)
    # Отчет от последната валидация (стъпка 10, вж. services/imports/validation.py).
    # Изчиства се при ново съпоставяне на колоните.
    validation_report = models.JSONField(_("validation report"), default=dict, blank=True)
    validated_at = models.DateTimeField(_("validated at"), null=True, blank=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("import batch")
        verbose_name_plural = _("import batches")
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(data_type__in=ImportDataType.values),
                name="data_import_batch_data_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(file_type__in=ImportFileType.values),
                name="data_import_batch_file_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(status__in=ImportStatus.values),
                name="data_import_batch_status_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["business", "created_at"], name="import_business_created_idx"),
            models.Index(fields=["business", "sha256"], name="import_business_sha_idx"),
        ]

    DataType = ImportDataType
    FileType = ImportFileType
    Status = ImportStatus

    def __str__(self):
        return f"{self.file_name} ({self.get_status_display()})"
