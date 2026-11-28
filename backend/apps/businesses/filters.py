"""
Прости филтри по query параметри за списъците с бизнес данни.

Без django-filter: параметрите са малко и се валидират ръчно.
Невалидна стойност → 400 с грешка по името на параметъра.

Пример:

    class SaleViewSet(DateRangeFilterMixin, BusinessScopedMixin, viewsets.ModelViewSet):
        date_filter_field = "sold_at"

        def apply_query_filters(self, queryset, params):
            queryset = super().apply_query_filters(queryset, params)
            source = parse_choice(params, "source", DataSource)
            ...
"""
from datetime import date, datetime, time, timedelta

from django.db import models
from django.utils import timezone
from django.utils.dateparse import parse_date as django_parse_date
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ValidationError


def _value(params, name):
    value = params.get(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def parse_date(params, name) -> date | None:
    """Дата във формат YYYY-MM-DD."""
    value = _value(params, name)
    if value is None:
        return None
    try:
        parsed = django_parse_date(value)
    except ValueError:
        parsed = None
    if parsed is None:
        raise ValidationError({name: [_("Enter a valid date in YYYY-MM-DD format.")]})
    return parsed


def parse_int(params, name, *, min_value=None, max_value=None) -> int | None:
    value = _value(params, name)
    if value is None:
        return None
    try:
        parsed = int(value)
    except ValueError:
        raise ValidationError({name: [_("Enter a whole number.")]})
    if (min_value is not None and parsed < min_value) or (
        max_value is not None and parsed > max_value
    ):
        raise ValidationError(
            {name: [_("Enter a number between %(min)s and %(max)s.") % {"min": min_value, "max": max_value}]}
        )
    return parsed


def parse_bool(params, name) -> bool | None:
    value = _value(params, name)
    if value is None:
        return None
    lowered = value.lower()
    if lowered in ("true", "1"):
        return True
    if lowered in ("false", "0"):
        return False
    raise ValidationError({name: [_("Use true or false.")]})


def parse_choice(params, name, choices: type[models.TextChoices]) -> str | None:
    value = _value(params, name)
    if value is None:
        return None
    if value not in choices.values:
        raise ValidationError(
            {name: [_("Unknown value. Allowed: %(values)s.") % {"values": ", ".join(choices.values)}]}
        )
    return value


def local_day_start(day: date) -> datetime:
    """Началото на деня в текущата часова зона (Europe/Sofia), като aware datetime."""
    return timezone.make_aware(datetime.combine(day, time.min), timezone.get_current_timezone())


class QueryFilterMixin:
    """
    Филтрите се прилагат само за списъка (action == "list").
    DRF вика filter_queryset() и в get_object(), а там query параметрите
    не трябва да влияят (и не трябва да връщат 400).
    """

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        if getattr(self, "action", None) != "list":
            return queryset
        return self.apply_query_filters(queryset, self.request.query_params)

    def apply_query_filters(self, queryset, params):
        return queryset


class DateRangeFilterMixin(QueryFilterMixin):
    """
    ?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD — и двете граници включително.

    За DateTimeField границите са дни по местното време (Europe/Sofia):
    продажба в 23:30 на 1 март влиза в date_to=2026-03-01, макар в UTC да е 21:30.
    """

    # Име на полето за дата в модела (sold_at, expense_date, review_date).
    date_filter_field = None

    def apply_query_filters(self, queryset, params):
        queryset = super().apply_query_filters(queryset, params)
        date_from = parse_date(params, "date_from")
        date_to = parse_date(params, "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_to": [_("date_to must be on or after date_from.")]})

        field = self.date_filter_field
        is_datetime = isinstance(queryset.model._meta.get_field(field), models.DateTimeField)
        if date_from:
            bound = local_day_start(date_from) if is_datetime else date_from
            queryset = queryset.filter(**{f"{field}__gte": bound})
        if date_to:
            if is_datetime:
                # < началото на следващия ден, за да влезе целият ден.
                queryset = queryset.filter(**{f"{field}__lt": local_day_start(date_to + timedelta(days=1))})
            else:
                queryset = queryset.filter(**{f"{field}__lte": date_to})
        return queryset
