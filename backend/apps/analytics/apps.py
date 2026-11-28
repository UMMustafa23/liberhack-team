from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AnalyticsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.analytics"
    verbose_name = _("Analytics")

    def ready(self):
        from apps.analytics import checks  # noqa: F401 — регистрира проверката
