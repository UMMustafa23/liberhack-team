"""Тестове за модела User (вход с имейл)."""
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

User = get_user_model()

# Само тестови данни.
TEST_PASSWORD = "Test-Only-Pass-123"


class UserModelTests(TestCase):
    def test_auth_user_model_is_custom_user(self):
        self.assertEqual(User._meta.label, "accounts.User")

    def test_email_is_login_field(self):
        self.assertEqual(User.USERNAME_FIELD, "email")
        self.assertEqual(User.REQUIRED_FIELDS, [])

    def test_username_and_date_joined_are_removed(self):
        for field_name in ("username", "date_joined"):
            with self.assertRaises(FieldDoesNotExist):
                User._meta.get_field(field_name)

    def test_create_user(self):
        user = User.objects.create_user(
            email="ivan@example.com",
            password=TEST_PASSWORD,
            first_name="Иван",
            last_name="Петров",
        )
        self.assertEqual(user.email, "ivan@example.com")
        self.assertEqual(user.first_name, "Иван")
        self.assertEqual(user.last_name, "Петров")
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertIsNotNone(user.created_at)
        self.assertIsNotNone(user.updated_at)
        self.assertEqual(str(user), "ivan@example.com")

    def test_password_is_hashed(self):
        user = User.objects.create_user(email="ivan@example.com", password=TEST_PASSWORD)
        self.assertNotEqual(user.password, TEST_PASSWORD)
        self.assertTrue(user.check_password(TEST_PASSWORD))

    def test_user_without_password_has_unusable_password(self):
        user = User.objects.create_user(email="ivan@example.com")
        self.assertFalse(user.has_usable_password())

    def test_email_is_required(self):
        for email in ("", None, "   "):
            with self.subTest(email=email), self.assertRaises(ValueError):
                User.objects.create_user(email=email, password=TEST_PASSWORD)

    def test_email_is_normalized_to_lowercase(self):
        user = User.objects.create_user(email="  Ivan.Petrov@Example.COM ", password=TEST_PASSWORD)
        self.assertEqual(user.email, "ivan.petrov@example.com")

    def test_email_is_normalized_on_save(self):
        user = User(email="Maria@Example.com")
        user.set_unusable_password()
        user.save()
        user.refresh_from_db()
        self.assertEqual(user.email, "maria@example.com")

    def test_email_is_unique(self):
        User.objects.create_user(email="ivan@example.com", password=TEST_PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(email="ivan@example.com", password=TEST_PASSWORD)

    def test_email_is_unique_case_insensitive(self):
        User.objects.create_user(email="ivan@example.com", password=TEST_PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(email="IVAN@example.com", password=TEST_PASSWORD)

    def test_case_insensitive_constraint_in_database(self):
        # Дори при заобикаляне на save() (напр. bulk_create) базата не допуска дубликат.
        User.objects.create_user(email="ivan@example.com", password=TEST_PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([User(email="Ivan@Example.com", password="!")])

    def test_full_clean_reports_duplicate_email(self):
        User.objects.create_user(email="ivan@example.com", password=TEST_PASSWORD)
        duplicate = User(email="IVAN@example.com", password="!")
        with self.assertRaises(ValidationError):
            duplicate.full_clean()

    def test_create_superuser(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=TEST_PASSWORD)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)

    def test_create_superuser_rejects_wrong_flags(self):
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email="admin@example.com", password=TEST_PASSWORD, is_staff=False
            )
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email="admin@example.com", password=TEST_PASSWORD, is_superuser=False
            )


class EmailAuthenticationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="ivan@example.com", password=TEST_PASSWORD)

    def test_authenticate_with_email(self):
        self.assertEqual(authenticate(email="ivan@example.com", password=TEST_PASSWORD), self.user)

    def test_authenticate_is_case_insensitive(self):
        self.assertEqual(authenticate(email="IVAN@Example.com", password=TEST_PASSWORD), self.user)

    def test_authenticate_fails_with_wrong_password(self):
        self.assertIsNone(authenticate(email="ivan@example.com", password="wrong-password"))

    def test_inactive_user_cannot_authenticate(self):
        self.user.is_active = False
        self.user.save()
        self.assertIsNone(authenticate(email="ivan@example.com", password=TEST_PASSWORD))
