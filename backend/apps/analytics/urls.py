"""URL адреси: /api/businesses/{business_pk}/analytics/..."""
from django.urls import path

from apps.analytics import views

app_name = "analytics"

urlpatterns = [
    path("overview/", views.OverviewView.as_view(), name="overview"),
    path("sales/", views.SalesTimeseriesView.as_view(), name="sales"),
    path("products/", views.TopProductsView.as_view(), name="products"),
]
