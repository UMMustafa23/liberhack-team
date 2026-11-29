"""Препоръки: генерация с evidence, непознати сигнали, без сигнали, статуси и права."""
from datetime import timedelta

from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.ai_engine.models import AIAnalysis
from apps.recommendations.models import Recommendation
from services.ai.client import FakeClient
from tests.data_helpers import make_expense, make_product, make_sale, sofia
from tests.test_businesses_api import BusinessAPITestCase


@override_settings(LLM_PROVIDER="fake", LLM_RATE_LIMIT_PER_MINUTE=20, LLM_RATE_LIMIT_PER_DAY=200)
class RecommendationAPITests(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        FakeClient.responses.clear()
        self.day = timezone.localdate() - timedelta(days=1)
        self.url = reverse("recommendations:recommendation-list", kwargs={"business_pk": self.business.pk})
        self.generate_url = reverse("recommendations:generate", kwargs={"business_pk": self.business.pk})

    def old_recommendation(self, **kwargs):
        return Recommendation.objects.create(
            business=self.business,
            category="sales",
            priority="low",
            title="Стара препоръка",
            explanation="Обяснение.",
            action_steps=["Стъпка."],
            confidence="medium",
            period_start=self.day,
            period_end=self.day,
            **kwargs,
        )

    def answer(self, signal_ids):
        FakeClient.responses.append({
            "summary": "Има продукт, който се продава под себестойността.",
            "recommendations": [
                {
                    "title": "Прегледайте цената",
                    "explanation": "Всяка продажба на продукта носи загуба.",
                    "action_steps": ["Вдигнете цената до целевата.", "Проверете себестойността."],
                    "expected_impact": "Продажбите на продукта спират да носят загуба.",
                    "signal_ids": signal_ids,
                    "metric_keys": ["products_below_cost"],
                    "confidence": "high",
                    "is_hypothesis": False,
                }
            ],
        })

    def add_loss_making_product(self):
        product = make_product(self.business, name="Торта", price="1.00", cost="2.00")
        make_sale(product, sold_at=sofia(self.day.year, self.day.month, self.day.day, 12, 0))

    def test_generate_sets_priority_and_evidence_and_supersedes_new(self):
        old_new = self.old_recommendation()
        old_accepted = self.old_recommendation(status="accepted")
        self.add_loss_making_product()
        self.answer(["price_below_cost"])

        self.login(self.viewer)
        self.assertEqual(self.client.post(self.generate_url, {}, format="json").status_code, 403)

        self.login(self.editor)
        response = self.client.post(self.generate_url, {}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        item = response.json()["recommendations"][0]
        self.assertEqual((item["priority"], item["category"], item["status"]), ("high", "pricing", "new"))
        self.assertEqual(item["evidence"]["metrics"], {"products_below_cost": 1})
        self.assertEqual(item["evidence"]["signals"][0]["details"]["products"][0]["name"], "Торта")

        old_new.refresh_from_db()
        old_accepted.refresh_from_db()
        self.assertEqual(old_new.status, "superseded")
        self.assertEqual(old_accepted.status, "accepted")

        self.login(self.viewer)
        listing = self.client.get(self.url, {"status": "new"})
        self.assertEqual([row["id"] for row in listing.json()["results"]], [item["id"]])

    def test_unknown_signal_ids_are_rejected(self):
        self.add_loss_making_product()
        self.answer(["invented_signal"])
        self.login(self.editor)
        response = self.client.post(self.generate_url, {}, format="json")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["error_code"], "ai_ungrounded_response")
        self.assertFalse(Recommendation.objects.exists())

    def test_no_signals_skips_llm(self):
        old_new = self.old_recommendation()
        make_expense(self.business, expense_date=self.day)
        self.login(self.editor)
        response = self.client.post(self.generate_url, {}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "no_signals")
        self.assertFalse(AIAnalysis.objects.exists())
        old_new.refresh_from_db()
        self.assertEqual(old_new.status, "superseded")

    def test_status_transitions(self):
        recommendation = self.old_recommendation()
        url = reverse(
            "recommendations:recommendation-detail",
            kwargs={"business_pk": self.business.pk, "pk": recommendation.pk},
        )
        self.login(self.viewer)
        self.assertEqual(self.client.patch(url, {"status": "accepted"}, format="json").status_code, 403)

        self.login(self.editor)
        self.assertEqual(self.client.patch(url, {"status": "done"}, format="json").status_code, 400)
        response = self.client.patch(url, {"status": "accepted", "status_comment": "Ще го направим."}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status_changed_by"], self.editor.pk)
        self.assertEqual(self.client.patch(url, {"status": "done"}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(url, {"status": "new"}, format="json").status_code, 400)

    def test_list_filters_by_several_statuses(self):
        new = self.old_recommendation()
        accepted = self.old_recommendation(status="accepted")
        self.old_recommendation(status="superseded")
        self.login(self.viewer)

        response = self.client.get(self.url, {"status": "new,accepted"})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual({item["id"] for item in response.json()["results"]}, {new.pk, accepted.pk})

        response = self.client.get(self.url, {"status": "superseded"})
        self.assertEqual(response.json()["count"], 1)
        self.assertEqual(self.client.get(self.url, {"status": "new,unknown"}).status_code, 400)
