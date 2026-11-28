"""URL адреси: /api/businesses/{business_pk}/imports/..."""
from django.urls import path

from apps.data_import.views import ImportBatchViewSet, ImportMappingViewSet

app_name = "imports"

import_list = ImportBatchViewSet.as_view({"get": "list", "post": "create"})
import_detail = ImportBatchViewSet.as_view({"get": "retrieve", "delete": "destroy"})
import_mapping = ImportMappingViewSet.as_view({"get": "retrieve_mapping", "put": "update_mapping"})
import_preview = ImportMappingViewSet.as_view({"get": "preview"})

urlpatterns = [
    path("", import_list, name="import-list"),
    path("<int:pk>/", import_detail, name="import-detail"),
    path("<int:pk>/mapping/", import_mapping, name="import-mapping"),
    path("<int:pk>/preview/", import_preview, name="import-preview"),
]
