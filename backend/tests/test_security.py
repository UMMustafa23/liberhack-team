"""
Тестове за сигурност на целия API.

Вместо да се изброяват ръчно, endpoint-ите под /api/businesses/{business_pk}/
се намират автоматично от URL конфигурацията. Така нов endpoint, който
забрави проверката на членството или ролята, проваля тези тестове.

Покрива:
- изолация между бизнеси: чужд потребител получава 404 за всеки метод
  на всеки endpoint и нищо в базата не се променя;
- анонимен потребител — 403 навсякъде;
- наблюдател (viewer) не може да променя данни;
- злонамерени параметри (SQL инжекция, огромни числа) не водят до 500;
- CSRF при истински вход със сесия, флагове на бисквитките, CORS и
  защитни HTTP заглавия.
"""
from django.apps import apps
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from rest_framework.test import APIClient

from apps.businesses.models import Business, BusinessMembership, MembershipRole
from apps.accounts.models import User
from tests.data_helpers import make_expense, make_product, make_review, make_sale
from tests.test_businesses_api import TEST_PASSWORD, BusinessAPITestCase

WRITE_METHODS = ("post", "put", "patch", "delete")
ALL_METHODS = ("get",) + WRITE_METHODS
ANY_PK = 1

# Записи, които viewer има право да прави (изрично, по дизайн):
# ценовият симулатор само изчислява и нищо не записва.
VIEWER_ALLOWED_WRITES = {("analytics:pricing-simulate", "post")}

# Таблиците с бизнес данни — броят им не трябва да се променя от отказаните заявки.
DATA_MODELS = (
    "products.Product", "sales.Sale", "expenses.Expense", "reviews.Review",
    "data_import.ImportBatch", "recommendations.Recommendation", "ai_engine.AIAnalysis",
    "ai_engine.MentorConversation", "businesses.Business", "businesses.BusinessMembership",
)

MALICIOUS_QUERIES = (
    {"date_from": "2026-01-01' OR '1'='1", "date_to": "2026-13-45"},
    {"date_from": "9999999-01-01", "page": "-1", "page_size": "100000000"},
    {"product": "1 OR 1=1", "rating": "999999999999999999999", "ordering": "password"},
    {"status": "<script>alert(1)</script>", "granularity": "../../etc/passwd"},
)


def business_endpoints():
    """(име, нужно ли е pk) за всички URL-и с business_pk."""
    found = []

    def walk(patterns, namespace, prefix_has_business):
        for entry in patterns:
            pattern = str(entry.pattern)
            has_business = prefix_has_business or "business_pk" in pattern
            if isinstance(entry, URLResolver):
                ns = ":".join(filter(None, [namespace, entry.namespace]))
                walk(entry.url_patterns, ns, has_business)
            elif isinstance(entry, URLPattern) and has_business and entry.name:
                name = f"{namespace}:{entry.name}" if namespace else entry.name
                found.append((name, "<int:pk>" in pattern))

    walk(get_resolver().url_patterns, "", False)
    return found


def endpoint_url(name, needs_pk, business_pk, pk=ANY_PK):
    kwargs = {"business_pk": business_pk}
    if needs_pk:
        kwargs["pk"] = pk
    return reverse(name, kwargs=kwargs)


def data_counts():
    return {label: apps.get_model(label).objects.count() for label in DATA_MODELS}


class EndpointDiscoveryTests(TestCase):
    def test_all_business_endpoints_are_discovered(self):
        names = {name for name, _ in business_endpoints()}
        # Пазим се от тихо „празно“ обхождане при промяна в urls.py.
        for expected in (
            "products:product-list", "sales:sale-detail", "expenses:expense-list", "reviews:analysis-list",
            "imports:import-confirm", "analytics:overview", "mentor:ask",
            "recommendations:generate", "businesses:member-detail",
        ):
            self.assertIn(expected, names)
        self.assertGreaterEqual(len(names), 30)


@override_settings(LLM_PROVIDER="fake")
class TenantIsolationSweepTests(BusinessAPITestCase):
    """Всеки endpoint на бизнеса, всеки метод — с чужд, анонимен и viewer потребител."""

    def setUp(self):
        super().setUp()
        cache.clear()
        product = make_product(self.business)
        make_sale(product)
        make_expense(self.business)
        make_review(self.business)
        self.endpoints = business_endpoints()

    def request(self, method, url):
        return getattr(self.client, method)(url, {}, format="json")

    def test_stranger_gets_404_everywhere_and_changes_nothing(self):
        self.login(self.stranger)  # owner на other_business, но не и член на self.business
        before = data_counts()
        for name, needs_pk in self.endpoints:
            url = endpoint_url(name, needs_pk, self.business.pk)
            for method in ALL_METHODS:
                with self.subTest(endpoint=name, method=method):
                    status = self.request(method, url).status_code
                    self.assertIn(status, (404, 405), f"{method.upper()} {url} → {status}")
        self.assertEqual(data_counts(), before)

    def test_unknown_business_is_404_not_500(self):
        self.login(self.owner)
        for name, needs_pk in self.endpoints:
            url = endpoint_url(name, needs_pk, 999_999_999)
            with self.subTest(endpoint=name):
                self.assertIn(self.client.get(url).status_code, (404, 405))

    def test_anonymous_gets_403_everywhere(self):
        before = data_counts()
        for name, needs_pk in self.endpoints:
            url = endpoint_url(name, needs_pk, self.business.pk)
            for method in ALL_METHODS:
                with self.subTest(endpoint=name, method=method):
                    status = self.request(method, url).status_code
                    self.assertIn(status, (401, 403), f"{method.upper()} {url} → {status}")
        self.assertEqual(data_counts(), before)

    def test_viewer_cannot_write(self):
        self.login(self.viewer)
        before = data_counts()
        for name, needs_pk in self.endpoints:
            url = endpoint_url(name, needs_pk, self.business.pk)
            for method in WRITE_METHODS:
                if (name, method) in VIEWER_ALLOWED_WRITES:
                    continue
                # Viewer може да напусне бизнеса сам (DELETE на своето членство) — тестваме чуждо.
                if name == "businesses:member-detail":
                    url = endpoint_url(name, True, self.business.pk, self.owner_membership().pk)
                with self.subTest(endpoint=name, method=method):
                    status = self.request(method, url).status_code
                    self.assertIn(status, (403, 404, 405), f"{method.upper()} {url} → {status}")
        self.assertEqual(data_counts(), before)

    def owner_membership(self):
        return BusinessMembership.objects.get(business=self.business, user=self.owner)

    def test_malicious_query_parameters_never_cause_500(self):
        self.login(self.owner)
        for name, needs_pk in self.endpoints:
            url = endpoint_url(name, needs_pk, self.business.pk)
            for params in MALICIOUS_QUERIES:
                with self.subTest(endpoint=name, params=params):
                    status = self.client.get(url, params).status_code
                    self.assertLess(status, 500, f"GET {url} {params} → {status}")

    def test_malicious_bodies_never_cause_500(self):
        self.login(self.owner)
        bodies = (
            {"amount": "1e400", "quantity": "NaN", "selling_price": "Infinity", "rating": 10**30},
            {"name": "x" * 100_000, "expense_date": "2026-02-30", "sold_at": "not-a-date"},
            {"product": {"$gt": ""}, "category": ["rent"], "status": None},
        )
        for name, needs_pk in self.endpoints:
            url = endpoint_url(name, needs_pk, self.business.pk)
            for method in ("post", "patch"):
                for body in bodies:
                    with self.subTest(endpoint=name, method=method):
                        status = getattr(self.client, method)(url, body, format="json").status_code
                        self.assertLess(status, 500, f"{method.upper()} {url} → {status}")


class BusinessListIsolationTests(BusinessAPITestCase):
    def test_business_list_and_detail_hide_foreign_businesses(self):
        self.login(self.owner)
        body = self.client.get(reverse("businesses:business-list")).json()
        ids = [item["id"] for item in (body["results"] if isinstance(body, dict) else body)]
        self.assertEqual(ids, [self.business.pk])
        url = reverse("businesses:business-detail", kwargs={"pk": self.other_business.pk})
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(url, {"name": "Хакнат"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertTrue(Business.objects.filter(pk=self.other_business.pk, name="Кафе Ъгъла").exists())

    def test_member_cannot_escalate_own_role(self):
        self.login(self.editor)
        membership = BusinessMembership.objects.get(business=self.business, user=self.editor)
        url = reverse("businesses:member-detail", kwargs={"business_pk": self.business.pk, "pk": membership.pk})
        self.assertIn(self.client.patch(url, {"role": "owner"}, format="json").status_code, (403, 404))
        membership.refresh_from_db()
        self.assertEqual(membership.role, MembershipRole.EDITOR)


@override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:3000"], CSRF_TRUSTED_ORIGINS=["http://localhost:3000"])
class SessionAndCsrfTests(TestCase):
    """Истински вход със сесия (не force_login) и клиент, който проверява CSRF като браузър."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(email="owner@example.com", password=TEST_PASSWORD)
        self.business = Business.objects.create(name="Пекарна")
        BusinessMembership.objects.create(user=self.user, business=self.business, role=MembershipRole.OWNER)
        self.client = APIClient(enforce_csrf_checks=True)
        self.products_url = reverse("products:product-list", kwargs={"business_pk": self.business.pk})

    def csrf(self):
        return self.client.get(reverse("auth:csrf")).json()["csrfToken"]

    def login(self):
        return self.client.post(
            reverse("auth:login"), {"email": self.user.email, "password": TEST_PASSWORD},
            format="json", HTTP_X_CSRFTOKEN=self.csrf(),
        )

    def test_login_without_csrf_token_is_rejected(self):
        self.csrf()  # има cookie, но не и заглавие
        response = self.client.post(
            reverse("auth:login"), {"email": self.user.email, "password": TEST_PASSWORD}, format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("sessionid", response.cookies)

    def test_session_cookie_flags(self):
        response = self.login()
        self.assertEqual(response.status_code, 200, response.content)
        cookie = response.cookies["sessionid"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")

    def test_authenticated_write_requires_csrf_token(self):
        self.assertEqual(self.login().status_code, 200)
        payload = {"name": "Кифла", "selling_price": "1.20"}
        self.assertEqual(self.client.post(self.products_url, payload, format="json").status_code, 403)
        wrong = self.client.post(self.products_url, payload, format="json", HTTP_X_CSRFTOKEN="x" * 64)
        self.assertEqual(wrong.status_code, 403)
        ok = self.client.post(self.products_url, payload, format="json", HTTP_X_CSRFTOKEN=self.csrf())
        self.assertEqual(ok.status_code, 201, ok.content)

    def test_login_rotates_session_key(self):
        self.client.get(reverse("auth:csrf"))
        self.client.session.save()
        before = self.client.session.session_key
        self.assertEqual(self.login().status_code, 200)
        self.assertNotEqual(self.client.session.session_key, before)

    def test_logout_invalidates_session(self):
        self.assertEqual(self.login().status_code, 200)
        stolen = self.client.cookies["sessionid"].value
        response = self.client.post(reverse("auth:logout"), format="json", HTTP_X_CSRFTOKEN=self.csrf())
        self.assertEqual(response.status_code, 204)
        replay = APIClient()
        replay.cookies["sessionid"] = stolen
        self.assertEqual(replay.get(reverse("auth:me")).status_code, 403)

    def test_wrong_password_message_does_not_reveal_accounts(self):
        def attempt(email):
            return self.client.post(
                reverse("auth:login"), {"email": email, "password": "Wrong-Pass-123"},
                format="json", HTTP_X_CSRFTOKEN=self.csrf(),
            )

        existing, missing = attempt(self.user.email), attempt("nobody@example.com")
        self.assertEqual(existing.status_code, missing.status_code)
        self.assertEqual(existing.json(), missing.json())

    def test_cors_allows_only_configured_origin(self):
        url = reverse("auth:csrf")
        allowed = self.client.get(url, HTTP_ORIGIN="http://localhost:3000")
        self.assertEqual(allowed["Access-Control-Allow-Origin"], "http://localhost:3000")
        self.assertEqual(allowed["Access-Control-Allow-Credentials"], "true")
        evil = self.client.get(url, HTTP_ORIGIN="https://evil.example.com")
        self.assertNotIn("Access-Control-Allow-Origin", evil)

    def test_security_headers(self):
        response = self.client.get(reverse("auth:csrf"))
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_password_hash_is_never_returned(self):
        self.assertEqual(self.login().status_code, 200)
        body = self.client.get(reverse("auth:me")).content.decode()
        self.assertNotIn("password", body)
        self.assertNotIn(self.user.password, body)
