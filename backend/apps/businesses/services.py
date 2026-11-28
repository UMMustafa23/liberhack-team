"""
Бизнес логика за бизнеси и членства.

Правилото „поне един owner“ се прилага тук, а не в модела: при изтриване на
целия бизнес членствата се трият каскадно и това трябва да е позволено.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business, BusinessMembership, MembershipRole


class LastOwnerError(ValidationError):
    """Действието би оставило бизнеса без нито един owner."""

    def __init__(self):
        super().__init__(
            _("A business must have at least one owner. Make another member an owner first."),
            code="last_owner",
        )


def businesses_for_user(user):
    """Бизнесите, в които потребителят е член, с анотация my_role."""
    role = BusinessMembership.objects.filter(business=OuterRef("pk"), user=user).values("role")[:1]
    return Business.objects.filter(memberships__user=user).annotate(my_role=Subquery(role))


@transaction.atomic
def create_business(*, owner, **fields) -> Business:
    """Създава бизнес и прави създателя owner — в една транзакция."""
    business = Business.objects.create(**fields)
    BusinessMembership.objects.create(user=owner, business=business, role=MembershipRole.OWNER)
    return business


def has_other_owner(membership: BusinessMembership) -> bool:
    return (
        BusinessMembership.objects.filter(business_id=membership.business_id, role=MembershipRole.OWNER)
        .exclude(pk=membership.pk)
        .exists()
    )


def _lock_membership(membership: BusinessMembership) -> BusinessMembership:
    # Заключваме реда на бизнеса: всички промени по членствата на един бизнес
    # минават последователно и две паралелни заявки не могат да махнат
    # едновременно двамата последни owner-и.
    Business.objects.select_for_update().filter(pk=membership.business_id).exists()
    # Четем ролята наново — може да е променена, докато сме чакали заключването.
    return get_object_or_404(BusinessMembership, pk=membership.pk)


@transaction.atomic
def change_member_role(membership: BusinessMembership, role: str) -> BusinessMembership:
    current = _lock_membership(membership)
    if current.role == MembershipRole.OWNER and role != MembershipRole.OWNER:
        if not has_other_owner(current):
            raise LastOwnerError()
    current.role = role
    current.save(update_fields=["role"])
    return current


@transaction.atomic
def remove_member(membership: BusinessMembership) -> None:
    current = _lock_membership(membership)
    if current.role == MembershipRole.OWNER and not has_other_owner(current):
        raise LastOwnerError()
    current.delete()
