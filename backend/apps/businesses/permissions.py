"""
Права за достъп до бизнес според ролята в BusinessMembership.

Ролите са подредени по ниво: viewer < editor < owner. По-високата роля
включва всички права на по-ниските.
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.businesses.models import MembershipRole

ROLE_RANK = {
    MembershipRole.VIEWER: 1,
    MembershipRole.EDITOR: 2,
    MembershipRole.OWNER: 3,
}


def has_role(role: str | None, required: str) -> bool:
    """True, ако ролята е поне толкова висока, колкото изисканата."""
    if role is None:
        return False
    return ROLE_RANK.get(role, 0) >= ROLE_RANK[required]


class RoleRequirementMixin:
    """
    Коя роля е нужна за заявката.

    По подразбиране: четене (GET/HEAD/OPTIONS) — read_role, всичко
    останало — write_role. View-то може да предефинира get_required_role().
    """

    read_role = MembershipRole.VIEWER
    write_role = MembershipRole.EDITOR

    def get_required_role(self, request) -> str:
        return self.read_role if request.method in SAFE_METHODS else self.write_role


class HasBusinessRole(BasePermission):
    """
    За view-та, вложени в бизнес (/api/businesses/{business_pk}/...).

    view.get_membership() връща 404, ако потребителят не е член на бизнеса —
    така не се разкрива дали бизнесът съществува. Член с недостатъчна роля
    получава 403.
    """

    def has_permission(self, request, view):
        membership = view.get_membership()
        return has_role(membership.role, view.get_required_role(request))


class HasBusinessObjectRole(BasePermission):
    """
    За самия Business (детайл). Обектът идва от queryset, който вече е
    филтриран по членство и анотиран с my_role (вж. services.businesses_for_user).
    """

    def has_object_permission(self, request, view, obj):
        return has_role(getattr(obj, "my_role", None), view.get_required_role(request))
