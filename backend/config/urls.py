"""Главни URL адреси на проекта."""
from django.contrib import admin
from django.urls import include, path

from config.views import HealthCheckView

# Данните на бизнеса са вложени под /api/businesses/{business_pk}/ (вж. BusinessScopedMixin).
BUSINESS_DATA = "api/businesses/<int:business_pk>/"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="health"),
    path("api/auth/", include("apps.accounts.urls", namespace="auth")),
    path("api/businesses/", include("apps.businesses.urls", namespace="businesses")),
    path(f"{BUSINESS_DATA}products/", include("apps.products.urls", namespace="products")),
    path(f"{BUSINESS_DATA}sales/", include("apps.sales.urls", namespace="sales")),
    path(f"{BUSINESS_DATA}expenses/", include("apps.expenses.urls", namespace="expenses")),
    path(f"{BUSINESS_DATA}reviews/", include("apps.reviews.urls", namespace="reviews")),
    path(f"{BUSINESS_DATA}imports/", include("apps.data_import.urls", namespace="imports")),
    path(f"{BUSINESS_DATA}analytics/", include("apps.analytics.urls", namespace="analytics")),
    path(f"{BUSINESS_DATA}mentor/", include("apps.ai_engine.urls", namespace="mentor")),
    path(f"{BUSINESS_DATA}recommendations/", include("apps.recommendations.urls", namespace="recommendations")),
]
