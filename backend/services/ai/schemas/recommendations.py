"""Препоръки: обяснение и конкретни стъпки за проблемите (сигналите), намерени от Python кода."""
from typing import Annotated

from pydantic import Field

from services.ai.schemas.base import AIResult
from services.ai.schemas.insights import Confidence


class RecommendationItem(AIResult):
    title: str = Field(min_length=1, max_length=120)
    explanation: str = Field(min_length=1, max_length=1500)
    action_steps: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(min_length=1, max_length=5)
    # Очакван ефект с думи, без нови числа.
    expected_impact: str = Field(default="", max_length=500)
    # id-тата на сигналите от входа; приоритетът и категорията се определят от тях на сървъра.
    signal_ids: list[str] = Field(min_length=1, max_length=5)
    metric_keys: list[str] = Field(min_length=1, max_length=10)
    confidence: Confidence
    is_hypothesis: bool


class RecommendationSet(AIResult):
    summary: str = Field(min_length=1, max_length=1000)
    recommendations: list[RecommendationItem] = Field(max_length=5)
    data_gaps: list[str] = Field(default_factory=list, max_length=10)

    @classmethod
    def example(cls) -> dict:
        return {
            "summary": "Тестов отговор без връзка с LLM.",
            "recommendations": [],
            "data_gaps": [],
        }
