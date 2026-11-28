"""URL адреси: /api/businesses/{business_pk}/products/..."""
from django.urls import path

from apps.products.views import ProductViewSet

app_name = "products"

product_list = ProductViewSet.as_view({"get": "list", "post": "create"})
product_detail = ProductViewSet.as_view(
    {"get": "retrieve", "patch": "partial_update", "delete": "destroy"}
)

urlpatterns = [
    path("", product_list, name="product-list"),
    path("<int:pk>/", product_detail, name="product-detail"),
]
