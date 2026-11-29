"""AI слой: лични данни, проверка на отговора, запис в AIAnalysis, лимити."""
from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.ai_engine.models import AIAnalysis
from apps.businesses.models import Business
from services.ai.client import FakeClient
from services.ai.errors import AIInvalidResponse, AIProviderError, AIRateLimitExceeded, AIUngroundedResponse
from services.ai.runner import run_analysis
from services.ai.schemas import BusinessInsights
from services.ai.validators import redact_text
from tests.test_businesses_api import TEST_PASSWORD

SNAPSHOT = {
    "metrics": {"revenue": "1250.40", "revenue_change_pct": "-12.3"},
    "note": "Клиент: ivan@example.com, тел. +359 888 123 456",
}


def insights(explanation, metric_keys=("revenue_change_pct",), **extra):
    return {
        "summary": "Приходите намаляват.",
        "insights": [
            {
                "title": "Спад на приходите",
                "explanation": explanation,
                "metric_keys": list(metric_keys),
                "confidence": "medium",
                "is_hypothesis": False,
            }
        ],
        **extra,
    }


@override_settings(LLM_PROVIDER="fake", LLM_RATE_LIMIT_PER_MINUTE=20, LLM_RATE_LIMIT_PER_DAY=200)
class RunAnalysisTests(TestCase):
    def setUp(self):
        cache.clear()
        FakeClient.responses.clear()
        self.business = Business.objects.create(name="Пекарна")
        self.user = User.objects.create_user(email="owner@example.com", password=TEST_PASSWORD)

    def run_insights(self):
        return run_analysis(
            business=self.business,
            user=self.user,
            analysis_type=AIAnalysis.Type.BUSINESS_INSIGHTS,
            task="Обясни промяната на приходите.",
            snapshot=SNAPSHOT,
            schema=BusinessInsights,
        )

    def test_success_is_saved_without_personal_data(self):
        FakeClient.responses.append(insights("Приходите са 1250,40 лв., с 12% по-малко."))
        analysis = self.run_insights()

        self.assertEqual(analysis.status, AIAnalysis.Status.SUCCESS)
        self.assertEqual(analysis.result["insights"][0]["metric_keys"], ["revenue_change_pct"])
        stored = str(AIAnalysis.objects.get().input_snapshot)
        self.assertNotIn("ivan@example.com", stored)
        self.assertNotIn("888 123 456", stored)
        self.assertIn("1250.40", stored)

    def test_invented_numbers_and_metrics_are_rejected(self):
        FakeClient.responses.append(insights("Разходите за брашно са се вдигнали с 18%.", metric_keys=["flour_cost"]))
        with self.assertRaises(AIUngroundedResponse) as ctx:
            self.run_insights()

        analysis = AIAnalysis.objects.get()
        self.assertEqual(analysis.status, AIAnalysis.Status.FAILED)
        self.assertIsNone(analysis.result)
        self.assertEqual(
            analysis.error_details, {"unknown_metrics": ["flour_cost"], "unknown_numbers": ["18"]}
        )
        self.assertEqual(ctx.exception.analysis, analysis)

    def test_response_outside_schema_is_rejected(self):
        FakeClient.responses.extend(["не е JSON", insights("Спад.", profit_forecast="9000")])
        for _ in range(2):
            with self.assertRaises(AIInvalidResponse):
                self.run_insights()
        self.assertEqual(
            list(AIAnalysis.objects.values_list("error_code", flat=True)), ["ai_invalid_response"] * 2
        )

    def test_provider_error_reason_is_saved(self):
        FakeClient.responses.append(AIProviderError("incomplete_response"))
        with self.assertRaises(AIProviderError):
            self.run_insights()
        analysis = AIAnalysis.objects.get()
        self.assertEqual(analysis.error_code, "ai_provider_error")
        self.assertEqual(analysis.error_details, {"reason": "incomplete_response"})

    @override_settings(LLM_RATE_LIMIT_PER_MINUTE=2)
    def test_rate_limit_blocks_without_saving(self):
        self.run_insights()
        self.run_insights()
        with self.assertRaises(AIRateLimitExceeded) as ctx:
            self.run_insights()
        self.assertEqual(ctx.exception.scope, "user_minute")
        self.assertEqual(AIAnalysis.objects.count(), 2)


class RedactionTests(TestCase):
    def test_personal_data_is_removed_but_amounts_stay(self):
        text = "Пишете на ana.petrova@mail.bg или 0888 123 456, IBAN BG80 BNBG 9661 1020 3456 78. Сума 1234.56 лв."
        clean = redact_text(text)
        for secret in ("ana.petrova", "0888 123 456", "BG80"):
            self.assertNotIn(secret, clean)
        self.assertIn("1234.56", clean)
