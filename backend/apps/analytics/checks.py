"""Проверка на settings.HEALTH_SCORE при `manage.py check` и при стартиране."""
from django.core.checks import Error, register
from django.core.exceptions import ImproperlyConfigured


@register()
def health_score_config_check(app_configs, **kwargs):
    from services.analytics.health import build_config

    try:
        build_config()
    except ImproperlyConfigured as error:
        return [Error(str(error), id="analytics.E001")]
    return []
