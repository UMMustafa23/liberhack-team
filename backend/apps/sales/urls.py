"""URL адреси: /api/businesses/{business_pk}/sales/..."""
from django.urls import path

from apps.sales.views import SaleViewSet

app_name = "sales"

sale_list = SaleViewSet.as_view({"get": "list", "post": "create"})
sale_detail = SaleViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"})

urlpatterns = [
    path("", sale_list, name="sale-list"),
    path("<int:pk>/", sale_detail, name="sale-detail"),
]
