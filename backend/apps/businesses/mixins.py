"""
Общ миксин за всички ресурси, които принадлежат на бизнес
(продукти, продажби, разходи, отзиви и т.н.).

Пример за бъдещо приложение:

    class ProductViewSet(BusinessScopedMixin, viewsets.ModelViewSet):
        queryset = Product.objects.all()
        serializer_class = ProductSerializer

    # urls.py: path("<int:business_pk>/products/", ...)

Миксинът:
- намира бизнеса само през членството на текущия потребител (иначе 404);
- проверява ролята (по подразбиране: четене — viewer, запис — editor);
- филтрира queryset-а по бизнеса;
- при създаване записва business автоматично (клиентът не може да го подмени).
"""
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated

from apps.businesses.models import BusinessMembership
from apps.businesses.permissions import HasBusinessRole, RoleRequirementMixin


class BusinessScopedMixin(RoleRequirementMixin):
    # Име на параметъра в URL с id на бизнеса.
    business_url_kwarg = "business_pk"
    # Поле в модела на ресурса, което сочи към Business.
    business_field = "business"
    # IsAuthenticated е първи: анонимният потребител получава 403, без заявка към БД.
    permission_classes = [IsAuthenticated, HasBusinessRole]

    def get_membership(self) -> BusinessMembership:
        # Кешира се за цялата заявка (permissions, queryset, create).
        if not hasattr(self, "_business_membership"):
            self._business_membership = get_object_or_404(
                BusinessMembership.objects.select_related("business"),
                business_id=self.kwargs[self.business_url_kwarg],
                user=self.request.user,
            )
        return self._business_membership

    @property
    def business(self):
        return self.get_membership().business

    def get_queryset(self):
        return super().get_queryset().filter(**{self.business_field: self.business})

    def get_serializer_context(self):
        context = super().get_serializer_context()
        # При генериране на схема/OPTIONS без kwargs бизнес няма.
        if self.business_url_kwarg in getattr(self, "kwargs", {}):
            context["business"] = self.business
        return context

    def perform_create(self, serializer):
        serializer.save(**{self.business_field: self.business})
