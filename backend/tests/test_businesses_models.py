"""Тестове за моделите Business и BusinessMembership."""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.businesses.models import Business, BusinessMembership

User = get_user_model()


class BusinessModelTests(TestCase):
    def test_create_business_with_defaults(self):
        business = Business.objects.create(name="Пекарна Слънце")
        self.assertEqual(business.category, Business.Category.OTHER)
        self.assertEqual(business.country, "BG")
        self.assertEqual(business.currency, Business.Currency.EUR)
        self.assertEqual(business.description, "")
        self.assertIsNotNone(business.created_at)
        self.assertIsNotNone(business.updated_at)
        self.assertEqual(str(business), "Пекарна Слънце")

    def test_create_business_with_all_fields(self):
        business = Business.objects.create(
            name="Кафе Ъгъла",
            category=Business.Category.CAFE,
            description="Малко кафе в центъра.",
            city="Пловдив",
            country="BG",
            currency=Business.Currency.EUR,
        )
        business.full_clean()
        self.assertEqual(business.city, "Пловдив")

    def test_full_clean_rejects_invalid_values(self):
        cases = {
            "category": "spaceship",
            "currency": "XXX",
            "country": "bg",
        }
        for field, value in cases.items():
            with self.subTest(field=field):
                business = Business(name="Тест", **{field: value})
                with self.assertRaises(ValidationError) as ctx:
                    business.full_clean()
                self.assertIn(field, ctx.exception.message_dict)

    def test_database_rejects_invalid_category(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Business.objects.create(name="Тест", category="spaceship")

    def test_database_rejects_invalid_currency(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Business.objects.create(name="Тест", currency="XXX")

    def test_database_rejects_invalid_country(self):
        for country in ("bg", "B1", "B"):
            with self.subTest(country=country):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    Business.objects.create(name="Тест", country=country)

    def test_name_is_required(self):
        with self.assertRaises(ValidationError):
            Business(name="").full_clean()


class BusinessMembershipModelTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.colleague = User.objects.create_user(email="colleague@example.com")
        self.bakery = Business.objects.create(name="Пекарна", category=Business.Category.BAKERY)
        self.cafe = Business.objects.create(name="Кафе", category=Business.Category.CAFE)

    def test_default_role_is_viewer(self):
        membership = BusinessMembership.objects.create(user=self.owner, business=self.bakery)
        self.assertEqual(membership.role, BusinessMembership.Role.VIEWER)
        self.assertIsNotNone(membership.created_at)

    def test_str(self):
        membership = BusinessMembership.objects.create(
            user=self.owner, business=self.bakery, role=BusinessMembership.Role.OWNER
        )
        self.assertIn("owner@example.com", str(membership))
        self.assertIn("Пекарна", str(membership))

    def test_user_business_pair_is_unique(self):
        BusinessMembership.objects.create(
            user=self.owner, business=self.bakery, role=BusinessMembership.Role.OWNER
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            BusinessMembership.objects.create(
                user=self.owner, business=self.bakery, role=BusinessMembership.Role.EDITOR
            )

    def test_full_clean_reports_duplicate_membership(self):
        BusinessMembership.objects.create(user=self.owner, business=self.bakery)
        with self.assertRaises(ValidationError):
            BusinessMembership(user=self.owner, business=self.bakery).full_clean()

    def test_user_can_be_member_of_several_businesses(self):
        BusinessMembership.objects.create(
            user=self.owner, business=self.bakery, role=BusinessMembership.Role.OWNER
        )
        BusinessMembership.objects.create(
            user=self.owner, business=self.cafe, role=BusinessMembership.Role.VIEWER
        )
        self.assertQuerySetEqual(
            self.owner.businesses.order_by("name"), [self.cafe, self.bakery]
        )

    def test_business_can_have_several_members(self):
        BusinessMembership.objects.create(
            user=self.owner, business=self.bakery, role=BusinessMembership.Role.OWNER
        )
        BusinessMembership.objects.create(
            user=self.colleague, business=self.bakery, role=BusinessMembership.Role.EDITOR
        )
        self.assertEqual(self.bakery.members.count(), 2)
        self.assertEqual(
            self.bakery.memberships.get(user=self.colleague).role,
            BusinessMembership.Role.EDITOR,
        )

    def test_database_rejects_invalid_role(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            BusinessMembership.objects.create(user=self.owner, business=self.bakery, role="god")

    def test_full_clean_rejects_invalid_role(self):
        with self.assertRaises(ValidationError):
            BusinessMembership(user=self.owner, business=self.bakery, role="god").full_clean()

    def test_deleting_business_deletes_memberships_but_not_users(self):
        BusinessMembership.objects.create(user=self.owner, business=self.bakery)
        self.bakery.delete()
        self.assertFalse(BusinessMembership.objects.exists())
        self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())

    def test_deleting_user_deletes_memberships_but_not_business(self):
        BusinessMembership.objects.create(user=self.owner, business=self.bakery)
        self.owner.delete()
        self.assertFalse(BusinessMembership.objects.exists())
        self.assertTrue(Business.objects.filter(pk=self.bakery.pk).exists())
