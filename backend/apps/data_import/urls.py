"""URL адреси: /api/businesses/{business_pk}/imports/..."""
from django.urls import path

from apps.data_import.views import ImportBatchViewSet

app_name = "imports"

import_list = ImportBatchViewSet.as_view({"get": "list", "post": "create"})
import_detail = ImportBatchViewSet.as_view({"get": "retrieve", "delete": "destroy"})

urlpatterns = [
    path("", import_list, name="import-list"),
    path("<int:pk>/", import_detail, name="import-detail"),
]
