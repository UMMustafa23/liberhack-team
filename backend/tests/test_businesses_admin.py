"""Тестове за правилото „поне един owner“ в Django admin."""
from django.contrib.auth import get_user_model
from django.forms import inlineformset_factory
from django.test import TestCase

from apps.businesses.admin import BusinessMembershipAdminForm, BusinessMembershipInlineFormSet
from apps.businesses.models import Business, BusinessMembership, MembershipRole

User = get_user_model()

MembershipFormSet = inlineformset_factory(
    Business,
    BusinessMembership,
    formset=BusinessMembershipInlineFormSet,
    fields=("user", "role"),
    extra=0,
)


class AdminOwnerRuleTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="Test-Only-Pass-123")
        self.viewer = User.objects.create_user(email="viewer@example.com", password="Test-Only-Pass-123")
        self.business = Business.objects.create(name="Тест")
        self.owner_m = BusinessMembership.objects.create(
            user=self.owner, business=self.business, role=MembershipRole.OWNER
        )
        self.viewer_m = BusinessMembership.objects.create(
            user=self.viewer, business=self.business, role=MembershipRole.VIEWER
        )

    def formset_data(self, owner_role="owner", delete_owner=False):
        data = {
            "memberships-TOTAL_FORMS": "2",
            "memberships-INITIAL_FORMS": "2",
            "memberships-0-id": str(self.owner_m.pk),
            "memberships-0-user": str(self.owner.pk),
            "memberships-0-role": owner_role,
            "memberships-1-id": str(self.viewer_m.pk),
            "memberships-1-user": str(self.viewer.pk),
            "memberships-1-role": "viewer",
        }
        if delete_owner:
            data["memberships-0-DELETE"] = "on"
        return data

    def test_inline_formset_requires_an_owner(self):
        self.assertTrue(MembershipFormSet(self.formset_data(), instance=self.business).is_valid())
        self.assertFalse(
            MembershipFormSet(self.formset_data(owner_role="editor"), instance=self.business).is_valid()
        )
        self.assertFalse(
            MembershipFormSet(self.formset_data(delete_owner=True), instance=self.business).is_valid()
        )

    def test_inline_formset_for_new_business_without_owner(self):
        data = {"memberships-TOTAL_FORMS": "0", "memberships-INITIAL_FORMS": "0"}
        self.assertFalse(MembershipFormSet(data, instance=Business(name="Нов")).is_valid())

    def test_membership_form_blocks_demoting_last_owner(self):
        data = {"user": self.owner.pk, "business": self.business.pk, "role": "editor"}
        form = BusinessMembershipAdminForm(data, instance=self.owner_m)
        self.assertFalse(form.is_valid())

        self.viewer_m.role = MembershipRole.OWNER
        self.viewer_m.save()
        form = BusinessMembershipAdminForm(data, instance=self.owner_m)
        self.assertTrue(form.is_valid(), form.errors)
