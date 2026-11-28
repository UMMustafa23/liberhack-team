"""Пагинация за списъците с бизнес данни (продукти, продажби, разходи, отзиви)."""
from rest_framework.pagination import PageNumberPagination


class BusinessDataPagination(PageNumberPagination):
    """
    ?page=2&page_size=100

    Отговорът е {"count", "next", "previous", "results"}.
    Ползва се само там, където е зададена изрично (pagination_class),
    за да не се променя форматът на вече съществуващите endpoint-и.
    """

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200
