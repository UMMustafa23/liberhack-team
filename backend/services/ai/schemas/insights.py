"""Изводи за бизнеса: обяснение на изчислените показатели (основа за AI Mentor и препоръките)."""
from typing import Literal

from pydantic import Field

from services.ai.schemas.base import AIResult

Confidence = Literal["low", "medium", "high"]


class Insight(AIResult):
    title: str = Field(min_length=1, max_length=120)
    explanation: str = Field(min_length=1, max_length=1500)
    # Ключове от входните показатели, на които се основава изводът.
    metric_keys: list[str] = Field(min_length=1, max_length=10)
    confidence: Confidence
    # Предположение (възможна причина), а не доказан факт.
    is_hypothesis: bool


class BusinessInsights(AIResult):
    summary: str = Field(min_length=1, max_length=1000)
    insights: list[Insight] = Field(max_length=10)
    # Какви данни липсват, за да е изводът по-сигурен.
    data_gaps: list[str] = Field(default_factory=list, max_length=10)

    @classmethod
    def example(cls) -> dict:
        return {
            "summary": "Тестов отговор без връзка с LLM.",
            "insights": [],
            "data_gaps": [],
        }
