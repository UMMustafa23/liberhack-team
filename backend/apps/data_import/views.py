"""
API за импорт на файлове: /api/businesses/{business_pk}/imports/

Само editor+ (и за четене: файловете съдържат сурови данни на бизнеса).
Стъпка 8: качване и проверка на файла. Стъпка 9: съпоставяне на колоните
и preview. Валидация и потвърждаване — стъпка 10.
"""
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers, status, viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.businesses.filters import QueryFilterMixin, parse_choice
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import MembershipRole
from apps.businesses.pagination import BusinessDataPagination
from apps.data_import.models import ImportBatch, ImportDataType, ImportStatus
from apps.data_import.serializers import (
    ColumnMappingSerializer,
    ImportBatchSerializer,
    ImportUploadSerializer,
)
from services.imports.errors import ImportFileError
from services.imports.fields import get_fields
from services.imports.mapping import (
    clean_mapping,
    detect_mapping,
    mapping_errors,
    missing_required,
    unmapped_columns,
)
from services.imports.preview import DEFAULT_PREVIEW_ROWS, MAX_PREVIEW_ROWS, preview_rows

# Допуск за полетата и границите на multipart заявката над размера на самия файл.
MULTIPART_OVERHEAD = 64 * 1024


class ImportBatchViewSet(QueryFilterMixin, BusinessScopedMixin, viewsets.ModelViewSet):
    """
    GET  .../imports/          — списък; филтри: status, data_type
    POST .../imports/          — multipart: file (.csv/.xlsx), data_type
    GET  .../imports/{id}/     — детайл
    DELETE .../imports/{id}/   — изтрива записа и файла (не и завършен импорт — 409)
    """

    queryset = ImportBatch.objects.all()
    serializer_class = ImportBatchSerializer
    pagination_class = BusinessDataPagination
    parser_classes = [MultiPartParser, FormParser]
    http_method_names = ["get", "post", "delete", "head", "options"]
    read_role = MembershipRole.EDITOR
    write_role = MembershipRole.EDITOR

    def get_throttles(self):
        if self.action == "create":
            self.throttle_scope = "import_upload"
            return [ScopedRateThrottle()]
        return super().get_throttles()

    def apply_query_filters(self, queryset, params):
        status_value = parse_choice(params, "status", ImportStatus)
        if status_value:
            queryset = queryset.filter(status=status_value)
        data_type = parse_choice(params, "data_type", ImportDataType)
        if data_type:
            queryset = queryset.filter(data_type=data_type)
        return queryset

    def create(self, request, *args, **kwargs):
        # Очевидно големите заявки се отказват, преди Django да прочете тялото.
        try:
            content_length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            content_length = 0
        if content_length > settings.IMPORT_MAX_FILE_SIZE + MULTIPART_OVERHEAD:
            return Response(
                {"detail": _("The file is too large. Maximum size: %(size)s MB.")
                 % {"size": settings.IMPORT_MAX_FILE_SIZE // (1024 * 1024)}},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        upload = ImportUploadSerializer(data=request.data, context=self.get_serializer_context())
        upload.is_valid(raise_exception=True)
        batch = upload.save(business=self.business, uploaded_by=request.user)

        data = ImportBatchSerializer(batch, context=self.get_serializer_context()).data
        # Първите редове — само за бърз преглед в отговора, в базата не се пазят.
        data["sample_rows"] = upload.inspected.table.sample_rows
        return Response(data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        if self.get_object().status == ImportStatus.COMPLETED:
            return Response(
                {"detail": _("A completed import cannot be deleted.")},
                status=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


# Съпоставянето може да се променя, докато данните не са записани.
MAPPING_EDITABLE = {ImportStatus.UPLOADED, ImportStatus.MAPPED, ImportStatus.VALIDATED}


class ImportMappingViewSet(BusinessScopedMixin, viewsets.GenericViewSet):
    """
    GET .../imports/{id}/mapping/  — полетата, колоните и текущото съпоставяне
    PUT .../imports/{id}/mapping/  — {"mapping": {поле: колона | null}} → статус "mapped"
    GET .../imports/{id}/preview/?rows=N — първите N реда (до 50) в целевите полета
    """

    queryset = ImportBatch.objects.all()
    serializer_class = ColumnMappingSerializer
    parser_classes = [JSONParser]
    read_role = MembershipRole.EDITOR
    write_role = MembershipRole.EDITOR

    def current_mapping(self, batch) -> dict:
        # Импорти отпреди стъпка 9 нямат съпоставяне — предлага се автоматично (без запис).
        if not batch.column_mapping:
            return detect_mapping(batch.data_type, batch.columns)
        return clean_mapping(batch.data_type, batch.column_mapping)

    def mapping_payload(self, batch, mapping) -> dict:
        return {
            "id": batch.id,
            "data_type": batch.data_type,
            "status": batch.status,
            "confirmed": batch.status in (ImportStatus.MAPPED, ImportStatus.VALIDATED),
            "columns": batch.columns,
            "fields": [
                {"name": f.name, "label": str(f.label), "type": f.type, "required": f.required}
                for f in get_fields(batch.data_type)
            ],
            "mapping": mapping,
            "unmapped_columns": unmapped_columns(batch.columns, mapping),
            "missing_required": missing_required(batch.data_type, mapping),
        }

    def conflict(self, batch):
        return Response(
            {"detail": _("The mapping cannot be changed for an import with status “%(status)s”.")
             % {"status": batch.get_status_display()}},
            status=status.HTTP_409_CONFLICT,
        )

    def retrieve_mapping(self, request, *args, **kwargs):
        batch = self.get_object()
        return Response(self.mapping_payload(batch, self.current_mapping(batch)))

    def update_mapping(self, request, *args, **kwargs):
        batch = self.get_object()
        if batch.status not in MAPPING_EDITABLE:
            return self.conflict(batch)
        serializer = self.get_serializer(data=request.data, context={**self.get_serializer_context(), "batch": batch})
        serializer.is_valid(raise_exception=True)
        batch.column_mapping = serializer.validated_data["mapping"]
        # Ново съпоставяне обезсилва предишната валидация (стъпка 10).
        batch.status = ImportStatus.MAPPED
        batch.save(update_fields=["column_mapping", "status", "updated_at"])
        return Response(self.mapping_payload(batch, batch.column_mapping))

    def preview(self, request, *args, **kwargs):
        batch = self.get_object()
        if batch.status not in MAPPING_EDITABLE:
            return self.conflict(batch)
        limit = self.parse_rows(request)

        mapping = self.current_mapping(batch)
        errors = mapping_errors(batch.data_type, batch.columns, mapping)
        if errors:
            return Response(
                {"detail": _("Map all required fields before the preview."), "mapping": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with batch.file.open("rb") as fileobj:
                rows = preview_rows(fileobj, batch.file_type, batch.data_type, batch.columns, mapping, limit)
        except ImportFileError as error:
            return Response({"detail": error.message, "code": error.code}, status=status.HTTP_400_BAD_REQUEST)
        except OSError:
            return Response(
                {"detail": _("The uploaded file is no longer available. Upload it again.")},
                status=status.HTTP_409_CONFLICT,
            )

        return Response({
            "id": batch.id,
            "data_type": batch.data_type,
            "mapping": mapping,
            "total_rows": batch.row_count,
            "rows": [row.as_dict() for row in rows],
            "rows_with_errors": sum(1 for row in rows if row.errors),
        })

    @staticmethod
    def parse_rows(request) -> int:
        raw = request.query_params.get("rows")
        if raw in (None, ""):
            return DEFAULT_PREVIEW_ROWS
        try:
            value = int(raw)
        except ValueError:
            value = 0
        if not 1 <= value <= MAX_PREVIEW_ROWS:
            raise serializers.ValidationError(
                {"rows": [_("Enter a whole number from 1 to %(max)s.") % {"max": MAX_PREVIEW_ROWS}]}
            )
        return value
