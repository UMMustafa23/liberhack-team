"""AI Mentor: отговор на въпрос за бизнеса, основан само на подадените показатели."""
from typing import Annotated

from pydantic import Field

from services.ai.schemas.base import AIResult
from services.ai.schemas.insights import Insight


class MentorAnswer(AIResult):
    answer: str = Field(min_length=1, max_length=3000)
    # Изводите, на които се основава отговорът (с metric_keys и is_hypothesis).
    insights: list[Insight] = Field(default_factory=list, max_length=5)
    # Какви данни липсват, за да е отговорът по-сигурен.
    data_gaps: list[str] = Field(default_factory=list, max_length=10)
    # Възможни следващи въпроси към ментора.
    suggested_questions: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        default_factory=list, max_length=3
    )

    @classmethod
    def example(cls) -> dict:
        return {
            "answer": "Тестов отговор без връзка с LLM.",
            "insights": [],
            "data_gaps": [],
            "suggested_questions": [],
        }
