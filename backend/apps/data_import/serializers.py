from rest_framework import serializers

from apps.data_import.models import ImportBatch, ImportDataType
from services.imports.errors import ImportFileError
from services.imports.file_checks import inspect_upload
from services.imports.mapping import clean_mapping, detect_mapping, mapping_errors
from services.imports.validation import ImportOptions


class ImportBatchSerializer(serializers.ModelSerializer):
    """Импорт за четене. Пътят до файла на сървъра не се връща."""

    class Meta:
        model = ImportBatch
        fields = (
            "id",
            "data_type",
            "file_name",
            "file_type",
            "file_size",
            "status",
            "columns",
            "column_mapping",
            "row_count",
            "imported_records",
            "rejected_records",
            "error_message",
            "uploaded_by",
            "validated_at",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ImportUploadSerializer(serializers.Serializer):
    """
    Качване на файл (multipart/form-data): file + data_type.

    Файлът се проверява изцяло (тип, размер, съдържание, заглавия) преди
    да се запише на диска. След is_valid() резултатът е в self.inspected.
    """

    # allow_empty_file: празният файл се отхвърля от inspect_upload с ясно съобщение.
    file = serializers.FileField(allow_empty_file=True)
    data_type = serializers.ChoiceField(choices=ImportDataType.choices)

    inspected = None

    def validate_file(self, uploaded_file):
        try:
            self.inspected = inspect_upload(uploaded_file)
        except ImportFileError as error:
            raise serializers.ValidationError(error.message, code=error.code)
        return uploaded_file

    def create(self, validated_data):
        inspected = self.inspected
        batch = ImportBatch(
            business=validated_data["business"],
            uploaded_by=validated_data.get("uploaded_by"),
            data_type=validated_data["data_type"],
            file=validated_data["file"],
            file_name=inspected.file_name,
            file_type=inspected.file_type,
            file_size=inspected.file_size,
            sha256=inspected.sha256,
            columns=inspected.table.columns,
            column_mapping=detect_mapping(validated_data["data_type"], inspected.table.columns),
            row_count=inspected.table.row_count,
        )
        try:
            batch.save()
        except Exception:
            # Файлът се записва на диска преди INSERT — при грешка в базата не оставяме „сирак“.
            if batch.file.name:
                batch.file.storage.delete(batch.file.name)
            raise
        return batch


class ColumnMappingSerializer(serializers.Serializer):
    """
    PUT .../imports/{id}/mapping/ — {"mapping": {поле: колона | null}}.
    Липсващите полета се приемат за null. batch се подава в context.
    """

    mapping = serializers.DictField(child=serializers.JSONField(allow_null=True), allow_empty=True)

    def validate_mapping(self, value):
        batch = self.context["batch"]
        errors = mapping_errors(batch.data_type, batch.columns, value)
        if errors:
            raise serializers.ValidationError(errors)
        return clean_mapping(batch.data_type, value)


class ImportOptionsSerializer(serializers.Serializer):
    """
    Опции за POST .../validate/ и .../confirm/ (всички по избор).
    Значенията по подразбиране са най-безопасните: при грешка нищо не се записва.
    """

    skip_invalid_rows = serializers.BooleanField(default=False)
    skip_duplicates = serializers.BooleanField(default=True)
    create_missing_products = serializers.BooleanField(default=False)
    allow_duplicate_file = serializers.BooleanField(default=False)

    def to_options(self) -> ImportOptions:
        return ImportOptions(**self.validated_data)
