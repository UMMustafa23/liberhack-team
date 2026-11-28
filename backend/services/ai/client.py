"""
Клиент към LLM доставчика.

Ключът се чете само от настройките на сървъра (LLM_API_KEY в .env) и никога
не се връща в отговори, не се записва в AIAnalysis и не се логва. Грешките от
доставчика се свеждат до тип и HTTP код, без текста им (може да съдържа данни
от заявката).

Доставчици (LLM_PROVIDER):
- openai — официалният SDK; работи и с OpenAI-съвместими API чрез LLM_BASE_URL;
- deepseek — DeepSeek през същия SDK (max_tokens, без режим „мислене“);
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
    # Новите модели на OpenAI приемат само max_completion_tokens.
    max_tokens_param = "max_completion_tokens"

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

    def request_options(self) -> dict:
        """Допълнителни параметри на заявката, специфични за доставчика."""
        options = {}
        if settings.LLM_TEMPERATURE is not None:
            options["temperature"] = settings.LLM_TEMPERATURE
        return options

    def complete_json(self, messages: list[dict], *, max_output_tokens: int) -> LLMResponse:
        import openai

        started = time.monotonic()
        try:
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                response_format={"type": "json_object"},
                **{self.max_tokens_param: max_output_tokens},
                **self.request_options(),
            )
        except openai.APIStatusError as exc:
            raise AIProviderError(f"{type(exc).__name__} (HTTP {exc.status_code})") from None
        except openai.OpenAIError as exc:
            raise AIProviderError(type(exc).__name__) from None

        choice = completion.choices[0] if completion.choices else None
        if choice is None or choice.finish_reason == "length":
            raise AIProviderError("incomplete_response")
        # content_filter, insufficient_system_resource, aborted и др. — отговорът не е годен.
        if choice.finish_reason != "stop":
            raise AIProviderError(f"finish_reason={choice.finish_reason}")
        content = choice.message.content or ""
        # DeepSeek в JSON режим подменя невалидния изход с интервали при finish_reason=stop.
        if not content.strip():
            raise AIProviderError("empty_response")
        usage = completion.usage
        return LLMResponse(
            content=content,
            model=completion.model or self.model,
            provider=self.provider,
            input_tokens=getattr(usage, "prompt_tokens", None),
            output_tokens=getattr(usage, "completion_tokens", None),
            duration_ms=int((time.monotonic() - started) * 1000),
        )


class DeepSeekClient(OpenAIClient):
    """
    DeepSeek през OpenAI-съвместимия API (https://api.deepseek.com).

    Разлики от OpenAI: лимитът на изхода е max_tokens; JSON режимът е само
    json_object; режимът „мислене“ е включен по подразбиране и се изключва
    с thinking={"type": "disabled"} (вж. LLM_DEEPSEEK_THINKING).
    """

    provider = "deepseek"
    max_tokens_param = "max_tokens"

    def request_options(self) -> dict:
        options = super().request_options()
        thinking = "enabled" if settings.LLM_DEEPSEEK_THINKING else "disabled"
        options["extra_body"] = {"thinking": {"type": thinking}}
        return options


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
    if provider == "deepseek":
        return DeepSeekClient()
    if provider == "fake":
        return FakeClient(default_response=default_response)
    raise AIConfigurationError(f"Непознат LLM_PROVIDER: {provider}")
