"""Командата seed_demo: създава коректни демо данни и е безопасна за повторно пускане."""
import os
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db.models import F
from django.test import TestCase

from apps.accounts.models import User
from apps.businesses.models import Business, MembershipRole
from apps.businesses.management.commands.seed_demo import DEMO_BUSINESS, DEMO_EMAIL
from apps.sales.models import Sale


def seed(*args):
    out = StringIO()
    call_command("seed_demo", "--password", "Demo-Only-Pass-123", *args, stdout=out)
    return out.getvalue()


class SeedDemoTests(TestCase):
    def test_creates_consistent_demo_data(self):
        output = seed()
        user = User.objects.get(email=DEMO_EMAIL)
        self.assertTrue(user.check_password("Demo-Only-Pass-123"))
        self.assertNotIn("Demo-Only-Pass-123", output)  # зададената парола не се печата

        business = Business.objects.get(name=DEMO_BUSINESS)
        self.assertEqual(business.memberships.get().role, MembershipRole.OWNER)
        self.assertGreater(business.sales.count(), 1000)
        self.assertGreater(business.expenses.count(), 10)
        self.assertGreater(business.reviews.count(), 5)
        # bulk_create не вика save(): сумите трябва да са попълнени правилно.
        self.assertFalse(Sale.objects.exclude(total_amount=F("quantity") * F("unit_price")).exists())
        # Историята за демото: един продукт се продава под себестойността.
        self.assertTrue(business.products.filter(unit_cost__gt=F("selling_price")).exists())

    def test_second_run_keeps_data_and_reset_recreates(self):
        seed()
        first = Business.objects.get(name=DEMO_BUSINESS)
        sales = first.sales.count()

        seed()
        self.assertEqual(Business.objects.filter(name=DEMO_BUSINESS).count(), 1)
        self.assertEqual(Business.objects.get(name=DEMO_BUSINESS).pk, first.pk)

        seed("--reset")
        recreated = Business.objects.get(name=DEMO_BUSINESS)
        self.assertNotEqual(recreated.pk, first.pk)
        self.assertEqual(recreated.sales.count(), sales)  # детерминирано
        self.assertEqual(User.objects.filter(email=DEMO_EMAIL).count(), 1)

    def test_generated_password_is_printed_once(self):
        out = StringIO()
        with mock.patch.dict(os.environ, {"DEMO_PASSWORD": ""}):
            call_command("seed_demo", stdout=out)
        self.assertIn("Парола (генерирана):", out.getvalue())
