"""
Периоди и интервали за анализа.

Всички граници са дни по местното време на проекта (Europe/Sofia, settings.TIME_ZONE):
продажба в 23:30 на 31 март е в март, макар в UTC да е 20:30 или 21:30.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# Период по подразбиране: последните 30 дни, включително днес.
DEFAULT_PERIOD_DAYS = 30
# Горна граница за дължината на периода (10 години).
MAX_PERIOD_DAYS = 3660


class Granularity(models.TextChoices):
    DAY = "day", _("Day")
    # ISO седмица: от понеделник до неделя.
    WEEK = "week", _("Week")
    MONTH = "month", _("Month")


# Най-дълъг период за всяка стъпка (за да не се връщат хиляди точки).
MAX_DAYS_FOR_GRANULARITY = {
    Granularity.DAY: 366,
    Granularity.WEEK: 5 * 366,
    Granularity.MONTH: MAX_PERIOD_DAYS,
}


def local_day_start(day: date) -> datetime:
    """Началото на деня в текущата часова зона (Europe/Sofia) като aware datetime."""
    return timezone.make_aware(datetime.combine(day, time.min), timezone.get_current_timezone())


@dataclass(frozen=True)
class Period:
    """Затворен интервал от дни [date_from; date_to]."""

    date_from: date
    date_to: date

    def __post_init__(self):
        if self.date_from > self.date_to:
            raise ValueError("date_from must be on or before date_to")

    @property
    def days(self) -> int:
        return (self.date_to - self.date_from).days + 1

    @property
    def start(self) -> datetime:
        """Първият момент от периода (включително)."""
        return local_day_start(self.date_from)

    @property
    def end(self) -> datetime:
        """Първият момент след периода (изключително)."""
        return local_day_start(self.date_to + timedelta(days=1))

    def previous(self) -> "Period":
        """Период със същата дължина непосредствено преди текущия."""
        prev_to = self.date_from - timedelta(days=1)
        return Period(prev_to - timedelta(days=self.days - 1), prev_to)

    def as_dict(self) -> dict:
        return {"date_from": self.date_from, "date_to": self.date_to, "days": self.days}


def default_period(today: date | None = None, days: int = DEFAULT_PERIOD_DAYS) -> Period:
    today = today or timezone.localdate()
    return Period(today - timedelta(days=days - 1), today)


def bucket_start(day: date, granularity: str) -> date:
    """Първият ден на интервала, в който попада денят."""
    if granularity == Granularity.WEEK:
        return day - timedelta(days=day.weekday())
    if granularity == Granularity.MONTH:
        return day.replace(day=1)
    return day


def _next_bucket(start: date, granularity: str) -> date:
    if granularity == Granularity.WEEK:
        return start + timedelta(days=7)
    if granularity == Granularity.MONTH:
        return (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    return start + timedelta(days=1)


def iter_buckets(period: Period, granularity: str):
    """
    Интервалите, които покриват периода, като (ключ, начало, край).

    Ключът е първият ден на целия интервал (понеделник, 1-во число), а началото
    и краят са отрязани до границите на периода: седмицата на 1 март (неделя)
    започва на 23 февруари, но в периода от 1 март влиза само 1 март.
    """
    key = bucket_start(period.date_from, granularity)
    while key <= period.date_to:
        following = _next_bucket(key, granularity)
        yield key, max(key, period.date_from), min(following - timedelta(days=1), period.date_to)
        key = following
