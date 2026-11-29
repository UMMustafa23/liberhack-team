"""Анализ на отзиви (Review Intelligence): положителни теми и оплаквания."""
from typing import Literal

from pydantic import Field

from services.ai.schemas.base import AIResult

Severity = Literal["low", "medium", "high"]


class ReviewTheme(AIResult):
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1000)
    # id-тата на отзивите, в които се среща темата. Броят на споменаванията
    # се изчислява от тях на сървъра, а не от модела.
    review_ids: list[int] = Field(min_length=1, max_length=200)


class Complaint(ReviewTheme):
    severity: Severity
    # Възможна посока за подобрение.
    suggested_action: str = Field(min_length=1, max_length=500)


class ReviewAnalysis(AIResult):
    summary: str = Field(min_length=1, max_length=1000)
    positive_themes: list[ReviewTheme] = Field(max_length=10)
    complaints: list[Complaint] = Field(max_length=10)
    # Какво липсва, за да е анализът по-сигурен.
    data_gaps: list[str] = Field(default_factory=list, max_length=10)

    @classmethod
    def example(cls) -> dict:
        return {
            "summary": "Тестов отговор без връзка с LLM.",
            "positive_themes": [],
            "complaints": [],
            "data_gaps": [],
        }
