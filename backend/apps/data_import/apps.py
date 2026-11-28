from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DataImportConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.data_import"
    verbose_name = _("Data import")

    def ready(self):
        # Регистрира сигнала за изтриване на файла заедно с ImportBatch.
        from apps.data_import import signals  # noqa: F401
