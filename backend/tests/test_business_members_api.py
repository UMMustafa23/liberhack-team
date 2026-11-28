"""
Тестове за участниците в бизнес (/api/businesses/{id}/members/)
и за BusinessScopedMixin, на който е изграден този endpoint.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.businesses import services
from apps.businesses.models import Business, BusinessMembership, MembershipRole
from tests.test_businesses_api import BusinessAPITestCase

User = get_user_model()


def members_url(business_pk):
    return reverse("businesses:member-list", kwargs={"business_pk": business_pk})


def member_url(business_pk, pk):
    return reverse("businesses:member-detail", kwargs={"business_pk": business_pk, "pk": pk})


class MembersAPITestCase(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        self.owner_m = BusinessMembership.objects.get(user=self.owner, business=self.business)
        self.editor_m = BusinessMembership.objects.get(user=self.editor, business=self.business)
        self.viewer_m = BusinessMembership.objects.get(user=self.viewer, business=self.business)
        self.stranger_m = BusinessMembership.objects.get(user=self.stranger, business=self.other_business)


class MemberListTests(MembersAPITestCase):
    def test_every_member_sees_the_team(self):
        for user in (self.owner, self.editor, self.viewer):
            with self.subTest(user=user.email):
                self.login(user)
                response = self.client.get(members_url(self.business.pk))
                self.assertEqual(response.status_code, 200)
                emails = {m["user"]["email"] for m in response.json()}
                self.assertEqual(emails, {"owner@example.com", "editor@example.com", "viewer@example.com"})

    def test_member_payload_has_no_sensitive_fields(self):
        self.login(self.viewer)
        member = self.client.get(members_url(self.business.pk)).json()[0]
        self.assertEqual(set(member), {"id", "user", "role", "created_at"})
        self.assertEqual(set(member["user"]), {"id", "email", "first_name", "last_name"})

    def test_anonymous_gets_403(self):
        self.assertEqual(self.client.get(members_url(self.business.pk)).status_code, 403)

    def test_non_member_gets_404(self):
        self.login(self.stranger)
        self.assertEqual(self.client.get(members_url(self.business.pk)).status_code, 404)
        self.assertEqual(self.client.get(members_url(999999)).status_code, 404)


class MemberIsolationTests(MembersAPITestCase):
    def test_membership_of_other_business_is_404_via_my_business(self):
        # Owner на моя бизнес, но membership id е от чуждия бизнес.
        self.login(self.owner)
        url = member_url(self.business.pk, self.stranger_m.pk)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"role": "viewer"}).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.stranger_m.refresh_from_db()
        self.assertEqual(self.stranger_m.role, MembershipRole.OWNER)

    def test_cannot_touch_members_of_foreign_business(self):
        self.login(self.owner)
        url = member_url(self.other_business.pk, self.stranger_m.pk)
        self.assertEqual(self.client.patch(url, {"role": "viewer"}).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertTrue(BusinessMembership.objects.filter(pk=self.stranger_m.pk).exists())


class MemberRoleChangeTests(MembersAPITestCase):
    def test_owner_changes_role(self):
        self.login(self.owner)
        response = self.client.patch(member_url(self.business.pk, self.viewer_m.pk), {"role": "editor"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], "editor")
        self.viewer_m.refresh_from_db()
        self.assertEqual(self.viewer_m.role, MembershipRole.EDITOR)

    def test_editor_and_viewer_cannot_change_roles(self):
        for user in (self.editor, self.viewer):
            with self.subTest(user=user.email):
                self.login(user)
                url = member_url(self.business.pk, self.editor_m.pk)
                self.assertEqual(self.client.patch(url, {"role": "owner"}).status_code, 403)
                # Включително собствената роля.
                own = BusinessMembership.objects.get(user=user, business=self.business)
                own_url = member_url(self.business.pk, own.pk)
                self.assertEqual(self.client.patch(own_url, {"role": "owner"}).status_code, 403)
        self.assertEqual(
            BusinessMembership.objects.filter(business=self.business, role=MembershipRole.OWNER).count(), 1
        )

    def test_invalid_role(self):
        self.login(self.owner)
        response = self.client.patch(member_url(self.business.pk, self.viewer_m.pk), {"role": "admin"})
        self.assertEqual(response.status_code, 400)

    def test_user_field_is_read_only(self):
        self.login(self.owner)
        response = self.client.patch(
            member_url(self.business.pk, self.viewer_m.pk), {"user": self.stranger.pk}
        )
        self.assertEqual(response.status_code, 200)
        self.viewer_m.refresh_from_db()
        self.assertEqual(self.viewer_m.user, self.viewer)

    def test_last_owner_cannot_demote_self(self):
        self.login(self.owner)
        response = self.client.patch(member_url(self.business.pk, self.owner_m.pk), {"role": "editor"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("role", response.json())
        self.owner_m.refresh_from_db()
        self.assertEqual(self.owner_m.role, MembershipRole.OWNER)

    def test_owner_can_step_down_when_another_owner_exists(self):
        self.login(self.owner)
        self.client.patch(member_url(self.business.pk, self.editor_m.pk), {"role": "owner"})
        response = self.client.patch(member_url(self.business.pk, self.owner_m.pk), {"role": "viewer"})
        self.assertEqual(response.status_code, 200)
        self.owner_m.refresh_from_db()
        self.assertEqual(self.owner_m.role, MembershipRole.VIEWER)
        # Вече viewer — не може да управлява участници.
        response = self.client.patch(member_url(self.business.pk, self.viewer_m.pk), {"role": "editor"})
        self.assertEqual(response.status_code, 403)


class MemberRemoveTests(MembersAPITestCase):
    def test_owner_removes_member(self):
        self.login(self.owner)
        response = self.client.delete(member_url(self.business.pk, self.editor_m.pk))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(BusinessMembership.objects.filter(pk=self.editor_m.pk).exists())

    def test_editor_cannot_remove_others(self):
        self.login(self.editor)
        self.assertEqual(self.client.delete(member_url(self.business.pk, self.viewer_m.pk)).status_code, 403)
        self.assertEqual(self.client.delete(member_url(self.business.pk, self.owner_m.pk)).status_code, 403)
        self.assertEqual(BusinessMembership.objects.filter(business=self.business).count(), 3)

    def test_any_member_can_leave(self):
        for user, membership in ((self.viewer, self.viewer_m), (self.editor, self.editor_m)):
            with self.subTest(user=user.email):
                self.login(user)
                response = self.client.delete(member_url(self.business.pk, membership.pk))
                self.assertEqual(response.status_code, 204)
                self.assertFalse(BusinessMembership.objects.filter(pk=membership.pk).exists())
                # След напускане бизнесът е недостъпен.
                self.assertEqual(self.client.get(members_url(self.business.pk)).status_code, 404)

    def test_last_owner_cannot_leave(self):
        self.login(self.owner)
        response = self.client.delete(member_url(self.business.pk, self.owner_m.pk))
        self.assertEqual(response.status_code, 400)
        self.assertTrue(BusinessMembership.objects.filter(pk=self.owner_m.pk).exists())

    def test_owner_can_leave_when_another_owner_exists(self):
        services.change_member_role(self.editor_m, MembershipRole.OWNER)
        self.login(self.owner)
        response = self.client.delete(member_url(self.business.pk, self.owner_m.pk))
        self.assertEqual(response.status_code, 204)

    def test_owner_cannot_remove_other_last_owner(self):
        # Двама owner-и: първият маха втория, после вторият не може да бъде махнат от никого.
        services.change_member_role(self.editor_m, MembershipRole.OWNER)
        self.login(self.owner)
        self.assertEqual(self.client.delete(member_url(self.business.pk, self.editor_m.pk)).status_code, 204)
        self.assertEqual(self.client.delete(member_url(self.business.pk, self.owner_m.pk)).status_code, 400)


class MembershipServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@example.com", password="Test-Only-Pass-123")
        self.other = User.objects.create_user(email="b@example.com", password="Test-Only-Pass-123")

    def test_create_business_makes_owner(self):
        business = services.create_business(owner=self.user, name="Тест")
        self.assertEqual(
            BusinessMembership.objects.get(business=business).role, MembershipRole.OWNER
        )

    def test_create_business_is_atomic(self):
        # Невалиден бизнес (CheckConstraint) — не остава нито бизнес, нито членство.
        from django.db import IntegrityError

        with self.assertRaises(IntegrityError):
            services.create_business(owner=self.user, name="Тест", country="bg")
        self.assertFalse(Business.objects.exists())
        self.assertFalse(BusinessMembership.objects.exists())

    def test_last_owner_rules(self):
        business = services.create_business(owner=self.user, name="Тест")
        owner_m = BusinessMembership.objects.get(business=business)
        with self.assertRaises(services.LastOwnerError):
            services.change_member_role(owner_m, MembershipRole.EDITOR)
        with self.assertRaises(services.LastOwnerError):
            services.remove_member(owner_m)
        # owner → owner не е промяна, позволено.
        services.change_member_role(owner_m, MembershipRole.OWNER)

    def test_stale_instance_is_reread(self):
        # Обектът в паметта е стар (viewer), а в базата вече е единствен owner.
        business = services.create_business(owner=self.user, name="Тест")
        owner_m = BusinessMembership.objects.get(business=business)
        stale = BusinessMembership.objects.get(pk=owner_m.pk)
        stale.role = MembershipRole.VIEWER
        with self.assertRaises(services.LastOwnerError):
            services.remove_member(stale)
