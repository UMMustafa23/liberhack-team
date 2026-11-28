"""Тестове за API на бизнесите: CRUD, матрица на правата, изолация между бизнеси."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.businesses.models import Business, BusinessMembership, MembershipRole
from apps.businesses.permissions import has_role

User = get_user_model()

# Само тестови данни.
TEST_PASSWORD = "Test-Only-Pass-123"


def list_url():
    return reverse("businesses:business-list")


def detail_url(pk):
    return reverse("businesses:business-detail", kwargs={"pk": pk})


class BusinessAPITestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(email="owner@example.com", password=TEST_PASSWORD)
        self.editor = User.objects.create_user(email="editor@example.com", password=TEST_PASSWORD)
        self.viewer = User.objects.create_user(email="viewer@example.com", password=TEST_PASSWORD)
        self.stranger = User.objects.create_user(email="stranger@example.com", password=TEST_PASSWORD)

        self.business = Business.objects.create(name="Пекарна Слънце", city="София")
        self.add_member(self.owner, self.business, MembershipRole.OWNER)
        self.add_member(self.editor, self.business, MembershipRole.EDITOR)
        self.add_member(self.viewer, self.business, MembershipRole.VIEWER)

        # Чужд бизнес, в който stranger е owner.
        self.other_business = Business.objects.create(name="Кафе Ъгъла")
        self.add_member(self.stranger, self.other_business, MembershipRole.OWNER)

    @staticmethod
    def add_member(user, business, role):
        return BusinessMembership.objects.create(user=user, business=business, role=role)

    def login(self, user):
        self.client.force_login(user)


class HasRoleTests(TestCase):
    def test_role_hierarchy(self):
        self.assertTrue(has_role(MembershipRole.OWNER, MembershipRole.EDITOR))
        self.assertTrue(has_role(MembershipRole.EDITOR, MembershipRole.EDITOR))
        self.assertTrue(has_role(MembershipRole.EDITOR, MembershipRole.VIEWER))
        self.assertFalse(has_role(MembershipRole.VIEWER, MembershipRole.EDITOR))
        self.assertFalse(has_role(MembershipRole.EDITOR, MembershipRole.OWNER))
        self.assertFalse(has_role(None, MembershipRole.VIEWER))
        self.assertFalse(has_role("unknown", MembershipRole.VIEWER))


class AnonymousAccessTests(BusinessAPITestCase):
    def test_anonymous_gets_403_everywhere(self):
        self.assertEqual(self.client.get(list_url()).status_code, 403)
        self.assertEqual(self.client.post(list_url(), {"name": "X"}).status_code, 403)
        self.assertEqual(self.client.get(detail_url(self.business.pk)).status_code, 403)
        self.assertEqual(self.client.patch(detail_url(self.business.pk), {"name": "X"}).status_code, 403)
        self.assertEqual(self.client.delete(detail_url(self.business.pk)).status_code, 403)
        self.assertEqual(Business.objects.count(), 2)


class BusinessListTests(BusinessAPITestCase):
    def test_lists_only_my_businesses_with_my_role(self):
        self.login(self.editor)
        response = self.client.get(list_url())
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual([b["id"] for b in body], [self.business.pk])
        self.assertEqual(body[0]["my_role"], "editor")

    def test_user_without_memberships_gets_empty_list(self):
        loner = User.objects.create_user(email="loner@example.com", password=TEST_PASSWORD)
        self.login(loner)
        self.assertEqual(self.client.get(list_url()).json(), [])

    def test_member_of_several_businesses_sees_each_once(self):
        self.add_member(self.owner, self.other_business, MembershipRole.VIEWER)
        self.login(self.owner)
        body = self.client.get(list_url()).json()
        roles = {b["id"]: b["my_role"] for b in body}
        self.assertEqual(len(body), 2)
        self.assertEqual(roles, {self.business.pk: "owner", self.other_business.pk: "viewer"})


class BusinessCreateTests(BusinessAPITestCase):
    def test_creator_becomes_owner(self):
        loner = User.objects.create_user(email="loner@example.com", password=TEST_PASSWORD)
        self.login(loner)
        response = self.client.post(
            list_url(),
            {"name": "Салон Роза", "category": "beauty", "city": "Варна", "country": "bg"},
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["my_role"], "owner")
        self.assertEqual(body["country"], "BG")
        self.assertEqual(body["currency"], "EUR")

        business = Business.objects.get(pk=body["id"])
        membership = BusinessMembership.objects.get(business=business)
        self.assertEqual(membership.user, loner)
        self.assertEqual(membership.role, MembershipRole.OWNER)

    def test_validation_errors(self):
        self.login(self.owner)
        cases = [
            {},
            {"name": ""},
            {"name": "X", "category": "spaceship"},
            {"name": "X", "currency": "XXX"},
            {"name": "X", "country": "BGR"},
            {"name": "X", "country": "B1"},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(list_url(), payload).status_code, 400)
        self.assertEqual(Business.objects.count(), 2)

    def test_read_only_fields_are_ignored(self):
        self.login(self.owner)
        response = self.client.post(list_url(), {"name": "X", "id": 999, "my_role": "viewer"})
        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.json()["id"], 999)
        self.assertEqual(response.json()["my_role"], "owner")


class BusinessDetailPermissionTests(BusinessAPITestCase):
    def test_every_member_can_retrieve(self):
        for user, role in ((self.owner, "owner"), (self.editor, "editor"), (self.viewer, "viewer")):
            with self.subTest(role=role):
                self.login(user)
                response = self.client.get(detail_url(self.business.pk))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["my_role"], role)

    def test_only_owner_can_patch(self):
        for user in (self.editor, self.viewer):
            with self.subTest(user=user.email):
                self.login(user)
                response = self.client.patch(detail_url(self.business.pk), {"name": "Хакнато"})
                self.assertEqual(response.status_code, 403)
        self.business.refresh_from_db()
        self.assertEqual(self.business.name, "Пекарна Слънце")

        self.login(self.owner)
        response = self.client.patch(
            detail_url(self.business.pk), {"name": "Пекарна Луна", "currency": "BGN"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Пекарна Луна")
        self.assertEqual(response.json()["my_role"], "owner")
        self.business.refresh_from_db()
        self.assertEqual(self.business.currency, "BGN")

    def test_put_is_not_allowed(self):
        self.login(self.owner)
        response = self.client.put(detail_url(self.business.pk), {"name": "X"})
        self.assertEqual(response.status_code, 405)

    def test_only_owner_can_delete(self):
        for user in (self.editor, self.viewer):
            with self.subTest(user=user.email):
                self.login(user)
                self.assertEqual(self.client.delete(detail_url(self.business.pk)).status_code, 403)
        self.assertTrue(Business.objects.filter(pk=self.business.pk).exists())

        self.login(self.owner)
        self.assertEqual(self.client.delete(detail_url(self.business.pk)).status_code, 204)
        self.assertFalse(Business.objects.filter(pk=self.business.pk).exists())
        self.assertFalse(BusinessMembership.objects.filter(business_id=self.business.pk).exists())
        # Потребителите остават.
        self.assertTrue(User.objects.filter(pk=self.editor.pk).exists())

    def test_staff_has_no_bypass(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=TEST_PASSWORD)
        self.login(admin)
        self.assertEqual(self.client.get(list_url()).json(), [])
        self.assertEqual(self.client.get(detail_url(self.business.pk)).status_code, 404)


class BusinessIsolationTests(BusinessAPITestCase):
    def test_foreign_business_is_404_for_any_method(self):
        self.login(self.owner)
        url = detail_url(self.other_business.pk)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "Хакнато"}).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.other_business.refresh_from_db()
        self.assertEqual(self.other_business.name, "Кафе Ъгъла")

    def test_foreign_and_missing_business_look_the_same(self):
        self.login(self.owner)
        foreign = self.client.get(detail_url(self.other_business.pk))
        missing = self.client.get(detail_url(999999))
        self.assertEqual(foreign.status_code, missing.status_code)
        self.assertEqual(foreign.json(), missing.json())

    def test_removed_member_loses_access(self):
        BusinessMembership.objects.filter(user=self.editor, business=self.business).delete()
        self.login(self.editor)
        self.assertEqual(self.client.get(detail_url(self.business.pk)).status_code, 404)
        self.assertEqual(self.client.get(list_url()).json(), [])
