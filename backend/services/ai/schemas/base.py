"""Общи Pydantic схеми за структурираните отговори на модела."""
from pydantic import BaseModel, ConfigDict


class AIResult(BaseModel):
    """
    Основа за всички отговори: непознати полета са грешка (моделът не може да
    добави свои „показатели“), низовете се подрязват.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @classmethod
    def example(cls) -> dict:
        """Валиден примерен отговор — за fake доставчика и за подсказката към модела."""
        raise NotImplementedError
