"""Анализ на отзиви: успешен анализ, малко отзиви, неподадени id, права."""
from datetime import timedelta

from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.ai_engine.models import AIAnalysis
from services.ai.client import FakeClient
from tests.data_helpers import make_review
from tests.test_businesses_api import BusinessAPITestCase


@override_settings(LLM_PROVIDER="fake", LLM_RATE_LIMIT_PER_MINUTE=20, LLM_RATE_LIMIT_PER_DAY=200)
class ReviewAnalysisAPITests(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        FakeClient.responses.clear()
        day = timezone.localdate() - timedelta(days=1)
        self.good = make_review(self.business, rating=5, review_date=day, review_text="Печивото е отлично.")
        self.slow = make_review(
            self.business, rating=2, review_date=day, review_text="Вкусно, но доставката е бавна. ivan@example.com"
        )
        self.late = make_review(self.business, rating=3, review_date=day, review_text="Поръчката закъсня.")
        self.foreign = make_review(self.other_business, review_date=day, review_text="Чужд отзив.")
        self.url = reverse("reviews:analysis-list", kwargs={"business_pk": self.business.pk})

    def answer(self, complaint_ids):
        FakeClient.responses.append({
            "summary": "Клиентите хвалят качеството, но се оплакват от доставката.",
            "positive_themes": [
                {"title": "Качество", "description": "Хвалят продуктите.", "review_ids": [self.good.pk]}
            ],
            "complaints": [
                {
                    "title": "Бавна доставка",
                    "description": "Поръчките закъсняват.",
                    "review_ids": complaint_ids,
                    "severity": "high",
                    "suggested_action": "Прегледайте процеса на доставка.",
                }
            ],
        })

    def test_success(self):
        self.answer([self.slow.pk, self.late.pk, self.slow.pk])
        self.login(self.editor)
        response = self.client.post(self.url, {}, format="json")

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        complaint = body["result"]["complaints"][0]
        self.assertEqual(complaint["review_ids"], [self.slow.pk, self.late.pk])
        self.assertEqual(complaint["mention_count"], 2)
        self.assertEqual(body["metrics"]["reviews_count"], 3)
        self.assertEqual(body["metrics"]["average_rating"], "3.33")
        snapshot = AIAnalysis.objects.get(pk=body["id"]).input_snapshot
        self.assertNotIn("ivan@example.com", str(snapshot))
        self.assertNotIn(self.foreign.pk, [r["id"] for r in snapshot["reviews"]])

        self.login(self.viewer)
        listing = self.client.get(self.url)
        self.assertEqual([item["id"] for item in listing.json()["results"]], [body["id"]])

    def test_not_enough_reviews_skips_llm(self):
        self.late.delete()
        self.login(self.editor)
        response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error_code"], "not_enough_reviews")
        self.assertFalse(AIAnalysis.objects.exists())

    def test_unknown_review_ids_are_rejected(self):
        self.answer([self.slow.pk, self.foreign.pk])
        self.login(self.editor)
        response = self.client.post(self.url, {}, format="json")
        self.assertEqual(response.status_code, 502)
        body = response.json()
        self.assertEqual(body["error_code"], "ai_ungrounded_response")
        failed = AIAnalysis.objects.get(pk=body["analysis_id"])
        self.assertEqual(failed.error_details, {"unknown_review_ids": [self.foreign.pk]})

    def test_permissions(self):
        self.login(self.viewer)
        self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 403)
        self.login(self.stranger)
        self.assertEqual(self.client.get(self.url).status_code, 404)
