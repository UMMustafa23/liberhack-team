"""
Интеграционен тест: целият път на потребителя през API, както го минава браузърът.

Регистрация → бизнес → импорт на продукти (CSV), продажби (XLSX) и отзиви (CSV)
през всички стъпки (качване, съпоставяне, проверка, потвърждаване) → ръчен
разход → аналитика, Health Score и ценови асистент → анализ на отзивите,
препоръки и AI Mentor (FakeClient) → изход.

Клиентът проверява CSRF като истинския браузър (enforce_csrf_checks=True):
всяка промяна изпраща X-CSRFToken, взет от GET /api/auth/csrf/.
"""
import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.ai_engine.models import AIAnalysis
from apps.businesses.models import BusinessMembership, DataSource, MembershipRole
from apps.products.models import Product
from apps.recommendations.models import Recommendation
from apps.reviews.models import Review
from apps.sales.models import Sale
from services.ai.client import FakeClient
from tests.test_import_files import xlsx_bytes

PASSWORD = "Integration-Test-Pass-2026"
THROTTLE_RATES = {
    **ScopedRateThrottle.THROTTLE_RATES,
    "import_upload": "1000/hour",
    "import_process": "1000/hour",
    "register": "1000/min",
    "login": "1000/min",
}


@override_settings(LLM_PROVIDER="fake", LLM_RATE_LIMIT_PER_MINUTE=20, LLM_RATE_LIMIT_PER_DAY=200)
class FullUserJourneyTests(TestCase):
    def setUp(self):
        cache.clear()
        FakeClient.responses.clear()
        self.storage_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(override_settings(IMPORT_STORAGE_ROOT=self.storage_dir))
        self.enterContext(mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", THROTTLE_RATES))
        self.client = APIClient(enforce_csrf_checks=True)
        self.day = timezone.localdate() - timedelta(days=2)

    # --- помощници ---

    def csrf(self):
        response = self.client.get(reverse("auth:csrf"))
        self.assertEqual(response.status_code, 200)
        return response.json()["csrfToken"]

    def send(self, method, url, data=None, fmt="json", expected=None):
        """Промяна с CSRF токен (както fetch от frontend-а)."""
        response = getattr(self.client, method)(url, data, format=fmt, HTTP_X_CSRFTOKEN=self.csrf())
        if expected is not None:
            self.assertEqual(response.status_code, expected, response.content)
        return response

    def business_url(self, name, **kwargs):
        return reverse(name, kwargs={"business_pk": self.business_id, **kwargs})

    def run_import(self, data_type, file, mapping):
        """Качване → съпоставяне → преглед → проверка → потвърждаване."""
        batch = self.send(
            "post", self.business_url("imports:import-list"),
            {"data_type": data_type, "file": file}, fmt="multipart", expected=201,
        ).json()
        pk = batch["id"]
        self.assertEqual(batch["status"], "uploaded")

        self.send("put", self.business_url("imports:import-mapping", pk=pk), {"mapping": mapping}, expected=200)
        preview = self.client.get(self.business_url("imports:import-preview", pk=pk))
        self.assertEqual(preview.status_code, 200, preview.content)

        report = self.send("post", self.business_url("imports:import-validate", pk=pk), {}, expected=200).json()
        self.assertEqual(report["summary"]["blocking"], [], report)

        result = self.send("post", self.business_url("imports:import-confirm", pk=pk), {}, expected=200).json()
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["rejected_records"], 0)
        return result

    # --- сценарий ---

    def test_full_user_journey(self):
        day = self.day
        period = {"date_from": (day - timedelta(days=6)).isoformat(), "date_to": day.isoformat()}

        # 1. Регистрация (влиза автоматично) и профил.
        # Без CSRF токен публичните POST заявки се отказват (login CSRF).
        register = {
            "email": "owner@example.com", "password": PASSWORD, "password_confirm": PASSWORD,
            "first_name": "Мария", "last_name": "Иванова",
        }
        self.assertEqual(self.client.post(reverse("auth:register"), register, format="json").status_code, 403)
        user = self.send("post", reverse("auth:register"), register, expected=201).json()
        self.assertEqual(self.client.get(reverse("auth:me")).json()["id"], user["id"])

        # 2. Бизнес — създателят е owner.
        business = self.send(
            "post", reverse("businesses:business-list"),
            {"name": "Пекарна Тест", "category": "bakery", "city": "Пловдив", "currency": "EUR"},
            expected=201,
        ).json()
        self.business_id = business["id"]
        self.assertEqual(business["my_role"], MembershipRole.OWNER)
        self.assertTrue(BusinessMembership.objects.filter(
            business_id=self.business_id, user_id=user["id"], role=MembershipRole.OWNER,
        ).exists())

        # 3. Импорт на продукти от CSV (български заглавия, запетая за десетични).
        products_csv = "Име;Цена;Себестойност\nХляб;2,00;0,80\nТорта;10,00;12,00\n".encode()
        result = self.run_import(
            "products", SimpleUploadedFile("продукти.csv", products_csv, content_type="text/csv"),
            {"name": "Име", "selling_price": "Цена", "unit_cost": "Себестойност"},
        )
        self.assertEqual(result["imported_records"], 2)
        bread = Product.objects.get(business_id=self.business_id, name="Хляб")
        self.assertEqual((bread.selling_price, bread.unit_cost), (Decimal("2.00"), Decimal("0.80")))
        self.assertEqual(bread.source, DataSource.IMPORT)

        # 4. Импорт на продажби от XLSX.
        sales_xlsx = xlsx_bytes([
            ["Дата", "Артикул", "Бр.", "Ед. цена"],
            [day.strftime("%d.%m.%Y"), "Хляб", 10, 2],
            [day.strftime("%d.%m.%Y"), "торта", 2, 10],
        ])
        result = self.run_import(
            "sales", SimpleUploadedFile("продажби.xlsx", sales_xlsx, content_type="application/octet-stream"),
            {"product": "Артикул", "quantity": "Бр.", "sold_at": "Дата", "unit_price": "Ед. цена"},
        )
        self.assertEqual(result["imported_records"], 2)
        self.assertEqual(Sale.objects.filter(business_id=self.business_id).count(), 2)

        # Същият файл още веднъж: проверката го отбелязва и потвърждаването се отказва.
        pk = self.send(
            "post", self.business_url("imports:import-list"),
            {"data_type": "sales", "file": SimpleUploadedFile("отново.xlsx", sales_xlsx)}, fmt="multipart",
            expected=201,
        ).json()["id"]
        self.send("put", self.business_url("imports:import-mapping", pk=pk), {"mapping": {
            "product": "Артикул", "quantity": "Бр.", "sold_at": "Дата", "unit_price": "Ед. цена",
        }}, expected=200)
        report = self.send("post", self.business_url("imports:import-validate", pk=pk), {}, expected=200).json()
        self.assertIn("duplicate_file", [w["code"] for w in report["file_warnings"]])
        self.send("post", self.business_url("imports:import-confirm", pk=pk), {}, expected=400)
        self.assertEqual(Sale.objects.filter(business_id=self.business_id).count(), 2)

        # 5. Импорт на отзиви от CSV.
        reviews_csv = (
            "Дата;Оценка;Текст\n"
            f"{day:%d.%m.%Y};5;Хлябът е страхотен.\n"
            f"{day:%d.%m.%Y};2;Доставката закъсня с два часа.\n"
            f"{day:%d.%m.%Y};3;Вкусно, но доставката е бавна.\n"
        ).encode()
        result = self.run_import(
            "reviews", SimpleUploadedFile("отзиви.csv", reviews_csv, content_type="text/csv"),
            {"review_date": "Дата", "rating": "Оценка", "review_text": "Текст"},
        )
        self.assertEqual(result["imported_records"], 3)

        # 6. Ръчен разход.
        self.send("post", self.business_url("expenses:expense-list"),
                  {"category": "rent", "amount": "50.00", "expense_date": day.isoformat()}, expected=201)

        # 7. Аналитика: числата са изчислени от системата, не от модела.
        overview = self.client.get(self.business_url("analytics:overview"), period)
        self.assertEqual(overview.status_code, 200, overview.content)
        text = overview.content.decode()
        # Приходи 10×2 + 2×10 = 40; разходи 50; себестойност 10×0,80 + 2×12 = 32.
        for value in ('"40.00"', '"50.00"', '"32.00"', '"-10.00"'):
            self.assertIn(value, text)

        health = self.client.get(self.business_url("analytics:health-score"), period)
        self.assertEqual(health.status_code, 200, health.content)

        pricing = self.client.get(self.business_url("analytics:pricing"), period)
        self.assertEqual(pricing.status_code, 200, pricing.content)
        self.assertIn("below_cost", pricing.content.decode())

        # 8. Анализ на отзивите (FakeClient вместо истински LLM).
        review_ids = sorted(Review.objects.filter(business_id=self.business_id).values_list("pk", flat=True))
        FakeClient.responses.append({
            "summary": "Хвалят хляба, оплакват се от доставката.",
            "positive_themes": [{"title": "Качество", "description": "Хвалят хляба.", "review_ids": review_ids[:1]}],
            "complaints": [{
                "title": "Бавна доставка", "description": "Поръчките закъсняват.",
                "review_ids": review_ids[1:], "severity": "high",
                "suggested_action": "Прегледайте процеса на доставка.",
            }],
        })
        analysis = self.send("post", self.business_url("reviews:analysis-list"), period, expected=201).json()
        self.assertEqual(analysis["result"]["complaints"][0]["mention_count"], 2)
        # Личните данни не се пращат към модела: снимката на входа няма имейла на потребителя.
        self.assertNotIn("owner@example.com", str(AIAnalysis.objects.get(pk=analysis["id"]).input_snapshot))

        # 9. Препоръки: сигналите идват от Python кода, моделът само ги обяснява.
        FakeClient.responses.append({
            "summary": "Тортата се продава под себестойността.",
            "recommendations": [{
                "title": "Прегледайте цената на тортата",
                "explanation": "Всяка продадена торта носи загуба.",
                "action_steps": ["Вдигнете цената над себестойността."],
                "expected_impact": "Продажбите на тортата спират да носят загуба.",
                "signal_ids": ["price_below_cost"],
                "metric_keys": ["products_below_cost"],
                "confidence": "high",
                "is_hypothesis": False,
            }],
        })
        generated = self.send("post", self.business_url("recommendations:generate"), period, expected=201).json()
        self.assertEqual(len(generated["recommendations"]), 1)
        recommendation = Recommendation.objects.get(business_id=self.business_id)
        self.assertEqual(recommendation.priority, "high")

        # Потребителят приема препоръката.
        self.send("patch", self.business_url("recommendations:recommendation-detail", pk=recommendation.pk),
                  {"status": "accepted"}, expected=200)
        recommendation.refresh_from_db()
        self.assertEqual(recommendation.status, "accepted")

        # 10. AI Mentor отговаря с контекста на бизнеса.
        FakeClient.responses.append({
            "answer": "Загубата идва от тортата и наема.",
            "insights": [{
                "title": "Нетна печалба", "explanation": "Разходите надвишават приходите.",
                "metric_keys": ["net_profit"], "confidence": "medium", "is_hypothesis": False,
            }],
        })
        turn = self.send("post", self.business_url("mentor:ask"),
                         {"question": "Защо съм на загуба?", **period}, expected=201).json()
        self.assertEqual(turn["turn"]["metrics"]["revenue"], "40.00")
        self.assertEqual(turn["turn"]["metrics"]["net_profit"], "-10.00")

        # 11. Изход: сесията е унищожена.
        self.send("post", reverse("auth:logout"), {}, expected=204)
        self.assertEqual(self.client.get(reverse("auth:me")).status_code, 403)
        self.assertEqual(self.client.get(self.business_url("analytics:overview")).status_code, 403)
