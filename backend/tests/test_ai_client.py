"""LLM клиентите: параметрите към OpenAI и DeepSeek и проверката на отговора (без мрежа)."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings

from services.ai.client import DeepSeekClient, OpenAIClient, get_client
from services.ai.errors import AIConfigurationError, AIProviderError

MESSAGES = [{"role": "system", "content": "Отговаряй с JSON."}, {"role": "user", "content": "{}"}]
LLM = {"LLM_API_KEY": "test-key", "LLM_TIMEOUT_SECONDS": 5, "LLM_MAX_RETRIES": 0, "LLM_TEMPERATURE": 0.2}


def completion(content='{"ok": true}', finish_reason="stop"):
    return SimpleNamespace(
        model="served-model",
        usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7),
        choices=[SimpleNamespace(finish_reason=finish_reason, message=SimpleNamespace(content=content))],
    )


class ClientTestCase(SimpleTestCase):
    def make(self, client_class, response=None):
        """Клиент с подменен openai.OpenAI; връща (клиент, mock на конструктора, mock на create)."""
        sdk = self.enterContext(mock.patch("openai.OpenAI"))
        create = sdk.return_value.chat.completions.create
        create.return_value = response or completion()
        return client_class(), sdk, create


@override_settings(**LLM, LLM_PROVIDER="deepseek", LLM_MODEL="deepseek-flash",
                   LLM_BASE_URL="https://api.deepseek.com", LLM_DEEPSEEK_THINKING=False)
class DeepSeekClientTests(ClientTestCase):
    def test_get_client(self):
        with mock.patch("openai.OpenAI"):
            self.assertIsInstance(get_client(), DeepSeekClient)

    def test_request_uses_deepseek_parameters(self):
        client, sdk, create = self.make(DeepSeekClient)
        response = client.complete_json(MESSAGES, max_output_tokens=2000)

        self.assertEqual(sdk.call_args.kwargs["base_url"], "https://api.deepseek.com")
        self.assertEqual(sdk.call_args.kwargs["api_key"], "test-key")
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["model"], "deepseek-flash")
        self.assertEqual(kwargs["max_tokens"], 2000)
        self.assertNotIn("max_completion_tokens", kwargs)
        self.assertEqual(kwargs["response_format"], {"type": "json_object"})
        self.assertEqual(kwargs["extra_body"], {"thinking": {"type": "disabled"}})
        self.assertEqual(kwargs["temperature"], 0.2)

        self.assertEqual(response.content, '{"ok": true}')
        self.assertEqual(response.provider, "deepseek")
        self.assertEqual((response.input_tokens, response.output_tokens), (11, 7))

    @override_settings(LLM_DEEPSEEK_THINKING=True)
    def test_thinking_can_be_enabled(self):
        client, _, create = self.make(DeepSeekClient)
        client.complete_json(MESSAGES, max_output_tokens=100)
        self.assertEqual(create.call_args.kwargs["extra_body"], {"thinking": {"type": "enabled"}})

    def test_blank_json_mode_output_is_an_error(self):
        # DeepSeek подменя невалидния JSON с интервали, а finish_reason остава stop.
        client, _, _ = self.make(DeepSeekClient, completion(content="   \n "))
        with self.assertRaisesMessage(AIProviderError, "empty_response"):
            client.complete_json(MESSAGES, max_output_tokens=100)

    def test_unusable_finish_reasons(self):
        for reason, message in (
            ("length", "incomplete_response"),
            ("content_filter", "finish_reason=content_filter"),
            ("insufficient_system_resource", "finish_reason=insufficient_system_resource"),
            ("aborted", "finish_reason=aborted"),
        ):
            with self.subTest(reason=reason):
                client, _, _ = self.make(DeepSeekClient, completion(finish_reason=reason))
                with self.assertRaisesMessage(AIProviderError, message):
                    client.complete_json(MESSAGES, max_output_tokens=100)

    @override_settings(LLM_API_KEY="your-api-key-here")
    def test_placeholder_key_is_not_configured(self):
        with mock.patch("openai.OpenAI"), self.assertRaises(AIConfigurationError):
            DeepSeekClient()


@override_settings(**LLM, LLM_PROVIDER="openai", LLM_MODEL="some-model", LLM_BASE_URL="")
class OpenAIClientTests(ClientTestCase):
    def test_request_keeps_openai_parameters(self):
        client, sdk, create = self.make(OpenAIClient)
        client.complete_json(MESSAGES, max_output_tokens=500)
        self.assertIsNone(sdk.call_args.kwargs["base_url"])
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["max_completion_tokens"], 500)
        self.assertNotIn("max_tokens", kwargs)
        self.assertNotIn("extra_body", kwargs)


class ProviderDefaultsTests(SimpleTestCase):
    """Стойностите по подразбиране в settings.py за LLM_PROVIDER=deepseek."""

    def load_settings(self, **env):
        import importlib

        import config.settings as module

        base = {"DJANGO_SECRET_KEY": "x" * 60, "DJANGO_DEBUG": "True", "POSTGRES_DB": "db",
                "POSTGRES_USER": "u", "POSTGRES_PASSWORD": "p", "LLM_MODEL": "", "LLM_BASE_URL": ""}
        try:
            with mock.patch.dict("os.environ", {**base, **env}), mock.patch("dotenv.load_dotenv"):
                loaded = importlib.reload(module)
                return SimpleNamespace(
                    LLM_MODEL=loaded.LLM_MODEL,
                    LLM_BASE_URL=loaded.LLM_BASE_URL,
                    LLM_DEEPSEEK_THINKING=loaded.LLM_DEEPSEEK_THINKING,
                )
        finally:
            importlib.reload(module)  # вече с истинската среда

    def test_deepseek_defaults(self):
        loaded = self.load_settings(LLM_PROVIDER="deepseek", LLM_MODEL="your-model-name")
        self.assertEqual(loaded.LLM_MODEL, "deepseek-flash")
        self.assertEqual(loaded.LLM_BASE_URL, "https://api.deepseek.com")
        self.assertFalse(loaded.LLM_DEEPSEEK_THINKING)

    def test_explicit_values_win(self):
        loaded = self.load_settings(LLM_PROVIDER="deepseek", LLM_MODEL="deepseek-v4-pro",
                                    LLM_BASE_URL="https://proxy.example.com")
        self.assertEqual(loaded.LLM_MODEL, "deepseek-v4-pro")
        self.assertEqual(loaded.LLM_BASE_URL, "https://proxy.example.com")

    def test_openai_has_no_defaults(self):
        loaded = self.load_settings(LLM_PROVIDER="openai")
        self.assertEqual((loaded.LLM_MODEL, loaded.LLM_BASE_URL), ("", ""))
