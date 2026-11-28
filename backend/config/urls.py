"""Главни URL адреси на проекта."""
from django.contrib import admin
from django.urls import include, path

from config.views import HealthCheckView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="health"),
    path("api/auth/", include("apps.accounts.urls", namespace="auth")),
    path("api/businesses/", include("apps.businesses.urls", namespace="businesses")),
]
