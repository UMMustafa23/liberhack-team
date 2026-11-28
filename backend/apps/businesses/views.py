"""
API на бизнесите (/api/businesses/...).

Достъпът е само през BusinessMembership. Чужд бизнес → 404,
недостатъчна роля → 403. Матрицата на правата е в permissions.py
и в атрибутите read_role / write_role на всяко view.
"""
from rest_framework import mixins, serializers, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.businesses import services
from apps.businesses.mixins import BusinessScopedMixin
from apps.businesses.models import BusinessMembership, MembershipRole
from apps.businesses.permissions import HasBusinessObjectRole, RoleRequirementMixin
from apps.businesses.serializers import BusinessMemberSerializer, BusinessSerializer


class BusinessViewSet(RoleRequirementMixin, viewsets.ModelViewSet):
    """
    GET/POST /api/businesses/ — моите бизнеси / нов бизнес (създателят е owner).
    GET/PATCH/DELETE /api/businesses/{id}/ — преглед: всеки член; промяна и изтриване: owner.
    """

    serializer_class = BusinessSerializer
    permission_classes = [IsAuthenticated, HasBusinessObjectRole]
    read_role = MembershipRole.VIEWER
    # Профилът (валута, категория) засяга всички данни — само owner.
    write_role = MembershipRole.OWNER

    def get_queryset(self):
        return services.businesses_for_user(self.request.user)

    def perform_create(self, serializer):
        # Всеки влязъл потребител може да създаде бизнес — проверка на роля няма.
        business = services.create_business(owner=self.request.user, **serializer.validated_data)
        business.my_role = MembershipRole.OWNER
        serializer.instance = business


class BusinessMemberViewSet(
    BusinessScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """
    GET /api/businesses/{business_pk}/members/ — участниците (всеки член).
    PATCH .../members/{id}/ — смяна на роля (owner).
    DELETE .../members/{id}/ — премахване (owner) или напускане (собственото членство).
    Добавянето на участници ще стане с покани в отделна стъпка.
    """

    queryset = BusinessMembership.objects.select_related("user").order_by("created_at", "id")
    serializer_class = BusinessMemberSerializer
    write_role = MembershipRole.OWNER

    def get_required_role(self, request):
        # Всеки член може да напусне бизнеса (DELETE на собственото членство).
        if request.method == "DELETE" and self.kwargs.get("pk") == self.get_membership().pk:
            return MembershipRole.VIEWER
        return super().get_required_role(request)

    def perform_update(self, serializer):
        role = serializer.validated_data.get("role")
        if role is None:
            return
        try:
            serializer.instance = services.change_member_role(serializer.instance, role)
        except services.LastOwnerError as exc:
            raise serializers.ValidationError({"role": exc.messages})

    def perform_destroy(self, instance):
        try:
            services.remove_member(instance)
        except services.LastOwnerError as exc:
            raise serializers.ValidationError({"detail": exc.messages})
