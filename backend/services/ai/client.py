"""
Клиент към LLM доставчика.

Ключът се чете само от настройките на сървъра (LLM_API_KEY в .env) и никога
не се връща в отговори, не се записва в AIAnalysis и не се логва. Грешките от
доставчика се свеждат до тип и HTTP код, без текста им (може да съдържа данни
от заявката).

Доставчици (LLM_PROVIDER):
- openai — официалният SDK; работи и с OpenAI-съвместими API чрез LLM_BASE_URL;
- fake — детерминиран отговор без мрежа, за разработка и тестове.
"""
import json
import time
from collections import deque
from dataclasses import dataclass

from django.conf import settings

from services.ai.errors import AIConfigurationError, AIProviderError

PLACEHOLDER_KEYS = {"", "your-api-key-here", "change-me"}


@dataclass(frozen=True)
class LLMResponse:
    content: str
    model: str
    provider: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    duration_ms: int | None = None


class OpenAIClient:
    provider = "openai"

    def __init__(self):
        from openai import OpenAI

        api_key = settings.LLM_API_KEY
        if api_key in PLACEHOLDER_KEYS:
            raise AIConfigurationError("LLM_API_KEY не е зададен.")
        if not settings.LLM_MODEL or settings.LLM_MODEL == "your-model-name":
            raise AIConfigurationError("LLM_MODEL не е зададен.")
        self.model = settings.LLM_MODEL
        self._client = OpenAI(
            api_key=api_key,
            base_url=settings.LLM_BASE_URL or None,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_retries=settings.LLM_MAX_RETRIES,
        )

    def complete_json(self, messages: list[dict], *, max_output_tokens: int) -> LLMResponse:
        import openai

        options = {}
        if settings.LLM_TEMPERATURE is not None:
            options["temperature"] = settings.LLM_TEMPERATURE
        started = time.monotonic()
        try:
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                response_format={"type": "json_object"},
                max_completion_tokens=max_output_tokens,
                **options,
            )
        except openai.APIStatusError as exc:
            raise AIProviderError(f"{type(exc).__name__} (HTTP {exc.status_code})") from None
        except openai.OpenAIError as exc:
            raise AIProviderError(type(exc).__name__) from None

        choice = completion.choices[0] if completion.choices else None
        if choice is None or choice.finish_reason == "length":
            raise AIProviderError("incomplete_response")
        usage = completion.usage
        return LLMResponse(
            content=choice.message.content or "",
            model=completion.model or self.model,
            provider=self.provider,
            input_tokens=getattr(usage, "prompt_tokens", None),
            output_tokens=getattr(usage, "completion_tokens", None),
            duration_ms=int((time.monotonic() - started) * 1000),
        )


class FakeClient:
    """
    Без мрежа. Връща поред отговорите от FakeClient.responses (str или dict),
    а когато опашката е празна — default_response, подаден от извикващия
    (обикновено примерът на схемата).
    """

    provider = "fake"
    model = "fake"
    responses: deque = deque()

    def __init__(self, default_response=None):
        self.default_response = default_response

    def complete_json(self, messages: list[dict], *, max_output_tokens: int) -> LLMResponse:
        payload = self.responses.popleft() if self.responses else self.default_response
        if isinstance(payload, Exception):
            raise payload
        content = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        return LLMResponse(content=content, model=self.model, provider=self.provider, duration_ms=0)


def get_client(*, default_response=None):
    provider = settings.LLM_PROVIDER
    if provider == "openai":
        return OpenAIClient()
    if provider == "fake":
        return FakeClient(default_response=default_response)
    raise AIConfigurationError(f"Непознат LLM_PROVIDER: {provider}")
