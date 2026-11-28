"""Тестове за Auth API (/api/auth/...): сесии, CSRF, throttling, нова парола."""
import re
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

User = get_user_model()

# Само тестови данни.
TEST_PASSWORD = "Test-Only-Pass-123"
NEW_PASSWORD = "Another-Test-Pass-456"

# Високи лимити за обикновените тестове; лимитите се проверяват отделно.
RELAXED_RATES = {
    "login": "1000/min",
    "register": "1000/min",
    "password_reset": "1000/min",
    "password_reset_confirm": "1000/min",
    "password_change": "1000/min",
}


class AuthAPITestCase(TestCase):
    def setUp(self):
        cache.clear()
        patcher = mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", RELAXED_RATES)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = APIClient()

    def create_user(self, email="ivan@example.com", password=TEST_PASSWORD, **extra):
        extra.setdefault("first_name", "Иван")
        extra.setdefault("last_name", "Петров")
        return User.objects.create_user(email=email, password=password, **extra)

    def register_payload(self, **overrides):
        payload = {
            "email": "maria@example.com",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "first_name": "Мария",
            "last_name": "Георгиева",
        }
        payload.update(overrides)
        return payload


class CsrfEndpointTests(AuthAPITestCase):
    def test_sets_cookie_and_returns_token(self):
        response = self.client.get(reverse("auth:csrf"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("csrftoken", response.cookies)
        self.assertTrue(response.json()["csrfToken"])


class RegisterTests(AuthAPITestCase):
    url = reverse("auth:register")

    def test_register_creates_user_and_logs_in(self):
        response = self.client.post(self.url, self.register_payload(email="  Maria@Example.COM "))
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["email"], "maria@example.com")
        self.assertEqual(body["first_name"], "Мария")
        self.assertNotIn("password", body)

        user = User.objects.get(email="maria@example.com")
        self.assertTrue(user.check_password(TEST_PASSWORD))
        self.assertFalse(user.is_staff)
        self.assertIn("sessionid", response.cookies)
        self.assertEqual(self.client.get(reverse("auth:me")).status_code, 200)

    def test_duplicate_email_is_rejected_case_insensitive(self):
        self.create_user(email="maria@example.com")
        response = self.client.post(self.url, self.register_payload(email="MARIA@example.com"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json())
        self.assertEqual(User.objects.count(), 1)

    def test_first_and_last_name_are_required(self):
        payload = self.register_payload()
        del payload["first_name"]
        payload["last_name"] = ""
        response = self.client.post(self.url, payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("first_name", response.json())
        self.assertIn("last_name", response.json())

    def test_password_confirmation_must_match(self):
        response = self.client.post(self.url, self.register_payload(password_confirm="Other-Pass-999"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("password_confirm", response.json())

    def test_weak_password_is_rejected(self):
        response = self.client.post(
            self.url, self.register_payload(password="12345678", password_confirm="12345678")
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())
        self.assertFalse(User.objects.exists())

    def test_cannot_set_staff_flags(self):
        response = self.client.post(
            self.url, self.register_payload(is_staff=True, is_superuser=True)
        )
        self.assertEqual(response.status_code, 201)
        user = User.objects.get()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)


class LoginLogoutTests(AuthAPITestCase):
    url = reverse("auth:login")

    def setUp(self):
        super().setUp()
        self.user = self.create_user()

    def test_login_with_valid_credentials(self):
        response = self.client.post(self.url, {"email": "IVAN@example.com", "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], "ivan@example.com")
        self.assertIn("sessionid", response.cookies)
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)

    def test_same_error_for_wrong_password_unknown_email_and_inactive_user(self):
        User.objects.create_user(email="inactive@example.com", password=TEST_PASSWORD, is_active=False)
        responses = [
            self.client.post(self.url, {"email": "ivan@example.com", "password": "wrong-pass"}),
            self.client.post(self.url, {"email": "nobody@example.com", "password": TEST_PASSWORD}),
            self.client.post(self.url, {"email": "inactive@example.com", "password": TEST_PASSWORD}),
        ]
        bodies = [r.json() for r in responses]
        for response in responses:
            self.assertEqual(response.status_code, 400)
        self.assertEqual(bodies[0], bodies[1])
        self.assertEqual(bodies[1], bodies[2])

    def test_login_rotates_session_key(self):
        session = self.client.session
        session["marker"] = "x"
        session.save()
        old_key = session.session_key
        self.client.post(self.url, {"email": "ivan@example.com", "password": TEST_PASSWORD})
        self.assertNotEqual(self.client.session.session_key, old_key)

    def test_logout_ends_session(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("auth:logout"))
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get(reverse("auth:me")).status_code, 403)

    def test_logout_requires_authentication(self):
        self.assertEqual(self.client.post(reverse("auth:logout")).status_code, 403)


class MeTests(AuthAPITestCase):
    url = reverse("auth:me")

    def setUp(self):
        super().setUp()
        self.user = self.create_user()

    def test_requires_authentication(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_get_profile(self):
        self.client.force_login(self.user)
        body = self.client.get(self.url).json()
        self.assertEqual(
            set(body), {"id", "email", "first_name", "last_name", "created_at", "updated_at"}
        )
        self.assertEqual(body["email"], "ivan@example.com")

    def test_patch_updates_names_but_not_email(self):
        self.client.force_login(self.user)
        response = self.client.patch(
            self.url, {"first_name": "Иво", "email": "hacker@example.com"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Иво")
        self.assertEqual(self.user.email, "ivan@example.com")

    def test_put_is_not_allowed(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.put(self.url, {}, format="json").status_code, 405)


class PasswordChangeTests(AuthAPITestCase):
    url = reverse("auth:password-change")

    def setUp(self):
        super().setUp()
        self.user = self.create_user()
        self.client.force_login(self.user)

    def payload(self, **overrides):
        data = {
            "current_password": TEST_PASSWORD,
            "new_password": NEW_PASSWORD,
            "new_password_confirm": NEW_PASSWORD,
        }
        data.update(overrides)
        return data

    def test_change_password_keeps_current_session(self):
        response = self.client.post(self.url, self.payload())
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertEqual(self.client.get(reverse("auth:me")).status_code, 200)

    def test_other_sessions_are_invalidated(self):
        other = APIClient()
        other.force_login(self.user)
        self.client.post(self.url, self.payload())
        self.assertEqual(other.get(reverse("auth:me")).status_code, 403)

    def test_wrong_current_password(self):
        response = self.client.post(self.url, self.payload(current_password="wrong-pass"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("current_password", response.json())

    def test_requires_authentication(self):
        self.assertEqual(APIClient().post(self.url, self.payload()).status_code, 403)


class PasswordResetTests(AuthAPITestCase):
    request_url = reverse("auth:password-reset")
    confirm_url = reverse("auth:password-reset-confirm")

    def setUp(self):
        super().setUp()
        self.user = self.create_user()

    def make_link_params(self, user=None):
        user = user or self.user
        return {
            "uid": urlsafe_base64_encode(force_bytes(user.pk)),
            "token": default_token_generator.make_token(user),
        }

    @override_settings(FRONTEND_URL="http://localhost:3000")
    def test_request_sends_email_with_frontend_link(self):
        response = self.client.post(self.request_url, {"email": "IVAN@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["ivan@example.com"])
        match = re.search(r"http://localhost:3000/reset-password\?uid=(\S+)&token=(\S+)", message.body)
        self.assertIsNotNone(match)

    def test_same_response_for_unknown_and_inactive_email(self):
        User.objects.create_user(email="inactive@example.com", password=TEST_PASSWORD, is_active=False)
        known = self.client.post(self.request_url, {"email": "ivan@example.com"})
        unknown = self.client.post(self.request_url, {"email": "nobody@example.com"})
        inactive = self.client.post(self.request_url, {"email": "inactive@example.com"})
        self.assertEqual(known.status_code, 200)
        self.assertEqual(known.json(), unknown.json())
        self.assertEqual(known.json(), inactive.json())
        self.assertEqual(len(mail.outbox), 1)

    def test_email_failure_does_not_change_response(self):
        with mock.patch("apps.accounts.emails.send_mail", side_effect=OSError("smtp down")):
            with self.assertLogs("apps.accounts.emails", level="ERROR"):
                response = self.client.post(self.request_url, {"email": "ivan@example.com"})
        self.assertEqual(response.status_code, 200)

    def test_confirm_sets_new_password_and_token_is_single_use(self):
        params = self.make_link_params()
        data = {**params, "new_password": NEW_PASSWORD, "new_password_confirm": NEW_PASSWORD}
        response = self.client.post(self.confirm_url, data)
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

        again = self.client.post(
            self.confirm_url,
            {**params, "new_password": "Third-Test-Pass-789", "new_password_confirm": "Third-Test-Pass-789"},
        )
        self.assertEqual(again.status_code, 400)
        self.assertIn("token", again.json())

    def test_confirm_with_invalid_token_or_uid(self):
        params = self.make_link_params()
        for bad in ({**params, "token": "bad-token"}, {**params, "uid": "bm90LWEtdXNlcg"}):
            response = self.client.post(
                self.confirm_url,
                {**bad, "new_password": NEW_PASSWORD, "new_password_confirm": NEW_PASSWORD},
            )
            self.assertEqual(response.status_code, 400)
            self.assertIn("token", response.json())
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(TEST_PASSWORD))

    def test_confirm_rejects_weak_password(self):
        response = self.client.post(
            self.confirm_url,
            {**self.make_link_params(), "new_password": "12345678", "new_password_confirm": "12345678"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.json())

    def test_reset_invalidates_existing_sessions(self):
        other = APIClient()
        other.force_login(self.user)
        self.client.post(
            self.confirm_url,
            {**self.make_link_params(), "new_password": NEW_PASSWORD, "new_password_confirm": NEW_PASSWORD},
        )
        self.assertEqual(other.get(reverse("auth:me")).status_code, 403)


class CsrfProtectionTests(AuthAPITestCase):
    def setUp(self):
        super().setUp()
        self.user = self.create_user()
        self.client = APIClient(enforce_csrf_checks=True)

    def test_login_without_csrf_token_is_rejected(self):
        response = self.client.post(
            reverse("auth:login"), {"email": "ivan@example.com", "password": TEST_PASSWORD}
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("CSRF", response.json()["detail"])

    def test_register_and_reset_without_csrf_token_are_rejected(self):
        self.assertEqual(
            self.client.post(reverse("auth:register"), self.register_payload()).status_code, 403
        )
        self.assertEqual(
            self.client.post(reverse("auth:password-reset"), {"email": "ivan@example.com"}).status_code,
            403,
        )

    def test_full_flow_with_csrf_token(self):
        token = self.client.get(reverse("auth:csrf")).json()["csrfToken"]
        response = self.client.post(
            reverse("auth:login"),
            {"email": "ivan@example.com", "password": TEST_PASSWORD},
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200)

        # След вход токенът се сменя — старият не важи за logout.
        self.assertEqual(
            self.client.post(reverse("auth:logout"), HTTP_X_CSRFTOKEN=token).status_code, 403
        )
        new_token = self.client.get(reverse("auth:csrf")).json()["csrfToken"]
        self.assertEqual(
            self.client.post(reverse("auth:logout"), HTTP_X_CSRFTOKEN=new_token).status_code, 204
        )


class ThrottlingTests(AuthAPITestCase):
    def test_login_is_throttled(self):
        self.create_user()
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"login": "3/min"}):
            codes = [
                self.client.post(
                    reverse("auth:login"), {"email": "ivan@example.com", "password": "wrong-pass"}
                ).status_code
                for _ in range(4)
            ]
        self.assertEqual(codes, [400, 400, 400, 429])

    def test_password_reset_is_throttled(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"password_reset": "2/hour"}):
            codes = [
                self.client.post(reverse("auth:password-reset"), {"email": "x@example.com"}).status_code
                for _ in range(3)
            ]
        self.assertEqual(codes, [200, 200, 429])

    def test_register_is_throttled(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"register": "1/hour"}):
            first = self.client.post(reverse("auth:register"), self.register_payload())
            second = self.client.post(
                reverse("auth:register"), self.register_payload(email="other@example.com")
            )
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 429)

    def test_x_forwarded_for_does_not_bypass_limit(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"password_reset": "1/hour"}):
            self.client.post(reverse("auth:password-reset"), {"email": "x@example.com"})
            response = self.client.post(
                reverse("auth:password-reset"),
                {"email": "x@example.com"},
                HTTP_X_FORWARDED_FOR="203.0.113.7",
            )
        self.assertEqual(response.status_code, 429)
