"""AI Mentor: въпрос с контекст и история, лични беседи, бизнес без данни."""
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from apps.ai_engine.models import AIAnalysis, MentorConversation
from services.ai.client import FakeClient
from tests.data_helpers import make_expense, make_product, make_sale
from tests.test_businesses_api import BusinessAPITestCase


@override_settings(LLM_PROVIDER="fake", LLM_RATE_LIMIT_PER_MINUTE=20, LLM_RATE_LIMIT_PER_DAY=200)
class MentorAPITests(BusinessAPITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        FakeClient.responses.clear()
        self.ask_url = reverse("mentor:ask", kwargs={"business_pk": self.business.pk})
        # Данните от tests.data_helpers са на 2026-03-01.
        self.period = {"date_from": "2026-03-01", "date_to": "2026-03-31"}

    def add_data(self):
        make_sale(make_product(self.business), quantity="4")
        make_expense(self.business, amount="3.00")

    def answer(self):
        FakeClient.responses.append({
            "answer": "Приходите покриват разходите; добавете себестойност за всички продукти.",
            "insights": [
                {
                    "title": "Печалба",
                    "explanation": "Нетната печалба е положителна.",
                    "metric_keys": ["net_profit", "revenue"],
                    "confidence": "medium",
                    "is_hypothesis": False,
                }
            ],
        })

    def test_ask_and_follow_up(self):
        self.add_data()
        self.login(self.editor)
        self.answer()
        first = self.client.post(self.ask_url, {"question": "Как върви бизнесът? ivan@example.com", **self.period}, format="json")
        self.assertEqual(first.status_code, 201, first.content)
        body = first.json()
        self.assertEqual(body["turn"]["metrics"]["revenue"], "10.00")
        self.assertEqual(body["turn"]["metrics"]["net_profit"], "7.00")
        self.assertNotIn("ivan@example.com", body["conversation"]["title"])

        self.answer()
        second = self.client.post(
            self.ask_url,
            {"question": "А какво да подобря?", "conversation_id": body["conversation"]["id"], **self.period},
            format="json",
        )
        self.assertEqual(second.status_code, 201, second.content)
        snapshot = AIAnalysis.objects.get(pk=second.json()["turn"]["id"]).input_snapshot
        self.assertEqual([item["role"] for item in snapshot["conversation"]], ["user", "assistant"])
        self.assertNotIn("ivan@example.com", str(snapshot))

        detail_kwargs = {"business_pk": self.business.pk, "pk": body["conversation"]["id"]}
        detail = self.client.get(reverse("mentor:conversation-detail", kwargs=detail_kwargs))
        self.assertEqual(len(detail.json()["turns"]), 2)

    def test_conversations_are_private(self):
        conversation = MentorConversation.objects.create(business=self.business, created_by=self.editor, title="Въпрос")
        detail_url = reverse(
            "mentor:conversation-detail", kwargs={"business_pk": self.business.pk, "pk": conversation.pk}
        )
        self.login(self.owner)
        self.assertEqual(self.client.get(detail_url).status_code, 404)
        self.assertEqual(self.client.delete(detail_url).status_code, 404)
        self.add_data()
        response = self.client.post(
            self.ask_url, {"question": "Как върви?", "conversation_id": conversation.pk}, format="json"
        )
        self.assertEqual(response.status_code, 404)

        self.login(self.viewer)
        self.assertEqual(self.client.post(self.ask_url, {"question": "Как върви?"}, format="json").status_code, 403)

    def test_no_business_data(self):
        self.login(self.editor)
        response = self.client.post(self.ask_url, {"question": "Как върви бизнесът?"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error_code"], "no_business_data")
        self.assertFalse(MentorConversation.objects.exists())
        self.assertFalse(AIAnalysis.objects.exists())
