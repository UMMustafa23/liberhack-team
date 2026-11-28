"""
API за импорт на файлове: /api/businesses/{business_pk}/imports/

Само editor+ (и за четене: файловете съдържат сурови данни на бизнеса).
Стъпка 8: качване и проверка на файла. Съпоставяне на колони и preview —
стъпка 9, валидация и потвърждаване — стъпка 10.
"""
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from rest_framework import status, viewsets
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.businesses.filters import QueryFilterMixin, parse_choice
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import MembershipRole
from apps.businesses.pagination import BusinessDataPagination
from apps.data_import.models import ImportBatch, ImportDataType, ImportStatus
from apps.data_import.serializers import ImportBatchSerializer, ImportUploadSerializer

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
