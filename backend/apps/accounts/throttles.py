"""Ограничения на броя заявки за auth endpoint-и."""
from rest_framework.throttling import ScopedRateThrottle


class IPScopedRateThrottle(ScopedRateThrottle):
    """
    Като ScopedRateThrottle, но ключът е винаги IP адресът.

    Стандартният клас брои влезлите потребители по user id. Регистрацията
    обаче влиза в новия профил и така всяка следваща заявка би получила нов
    ключ — лимитът би се заобикалял. Затова публичните endpoint-и броят по IP.
    """

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
