"""One function the whole team uses to call an LLM: `ask_ai(...)`.

Switch providers with AI_PROVIDER in .env. "mock" returns canned answers,
so the app (and your demo) still works if the Wi-Fi or API key dies.
"""

import json

import httpx

from .config import settings


class AIError(Exception):
    pass


async def ask_ai(prompt: str, system: str = "You are a helpful assistant.", json_mode: bool = False) -> str:
    """Send a prompt, get text back. With json_mode=True, the model is told to reply in JSON only."""
    if json_mode:
        system += "\nReply with valid JSON only. No markdown, no explanation."

    provider = settings.ai_provider
    if provider == "anthropic" and settings.anthropic_api_key:
        return await _anthropic(prompt, system)
    if provider == "openai" and settings.openai_api_key:
        return await _openai(prompt, system, json_mode)
    return _mock(prompt, json_mode)


async def ask_ai_json(prompt: str, system: str = "You are a helpful assistant.") -> dict | list:
    """Like ask_ai but parses the JSON for you."""
    raw = await ask_ai(prompt, system, json_mode=True)
    raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise AIError(f"Model did not return valid JSON: {raw[:200]}") from e


async def _anthropic(prompt: str, system: str) -> str:
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.anthropic_api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": settings.anthropic_model,
                "max_tokens": 1024,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    if r.status_code != 200:
        raise AIError(f"Anthropic error {r.status_code}: {r.text[:300]}")
    return "".join(block.get("text", "") for block in r.json()["content"])


async def _openai(prompt: str, system: str, json_mode: bool) -> str:
    body: dict = {
        "model": settings.openai_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            f"{settings.openai_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json=body,
        )
    if r.status_code != 200:
        raise AIError(f"OpenAI error {r.status_code}: {r.text[:300]}")
    return r.json()["choices"][0]["message"]["content"]


def _mock(prompt: str, json_mode: bool) -> str:
    if json_mode:
        return json.dumps({"summary": f"(mock) Summary of: {prompt[:60]}", "tags": ["demo", "mock"]})
    return f"(mock AI) You said: “{prompt[:120]}”. Set AI_PROVIDER and an API key in backend/.env for real answers."
