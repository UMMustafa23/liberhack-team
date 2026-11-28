"""
Лимит на AI заявките (през кеша на Django, фиксирани прозорци).

- на потребител и на бизнес: LLM_RATE_LIMIT_PER_MINUTE заявки в минута;
- на бизнес: LLM_RATE_LIMIT_PER_DAY заявки на ден (по Europe/Sofia).

Докато кешът е LocMem, лимитите важат за един процес (вж. CACHES в settings).
"""
import time
from datetime import datetime, timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from services.ai.errors import AIRateLimitExceeded


def _hit(key: str, timeout: int) -> int:
    if cache.add(key, 1, timeout):
        return 1
    try:
        return cache.incr(key)
    except ValueError:  # ключът е изтекъл между add и incr
        cache.add(key, 1, timeout)
        return 1


def _seconds_to_midnight() -> int:
    now = timezone.localtime()
    midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=now.tzinfo)
    return max(1, int((midnight - now).total_seconds()))


def check_rate_limit(*, business_id: int, user_id: int | None) -> None:
    """Отчита една заявка; AIRateLimitExceeded, ако някой лимит е надвишен."""
    minute = int(time.time() // 60)
    retry_minute = 60 - int(time.time() % 60)
    day = timezone.localdate().isoformat()

    windows = [
        ("business_minute", f"ai:rl:b{business_id}:m{minute}", 120, settings.LLM_RATE_LIMIT_PER_MINUTE, retry_minute),
        ("business_day", f"ai:rl:b{business_id}:d{day}", 60 * 60 * 25, settings.LLM_RATE_LIMIT_PER_DAY, None),
    ]
    if user_id is not None:
        windows.insert(
            0, ("user_minute", f"ai:rl:u{user_id}:m{minute}", 120, settings.LLM_RATE_LIMIT_PER_MINUTE, retry_minute)
        )

    for scope, key, timeout, limit, retry_after in windows:
        if _hit(key, timeout) > limit:
            raise AIRateLimitExceeded(
                scope, retry_after=retry_after or _seconds_to_midnight(), scope=scope
            )
