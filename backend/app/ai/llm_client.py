"""The ONLY place that talks to an LLM provider. Everything else calls complete_json().

Why one place: easy to mock in tests, easy to swap provider, one place for timeout/error handling.
LLM_PROVIDER = none      -> not configured: callers use their offline rule-based path
               anthropic -> Anthropic Messages API
               openai    -> any OpenAI-compatible /chat/completions server (set LLM_BASE_URL for others)
               groq      -> Groq (free tier). It speaks the OpenAI protocol, so it uses the same code with
                            base URL https://api.groq.com/openai/v1 and a default model of llama-3.1-8b-instant
"""
import json
import re

import httpx

from app import config


class LlmUnavailable(Exception):
    """Raised when there is no provider, the call times out, or the reply cannot be used."""


def is_configured() -> bool:
    return config.LLM_PROVIDER in ("anthropic", "openai", "groq") and bool(config.LLM_API_KEY)


def _extract_json(text: str) -> dict:
    """Models sometimes wrap JSON in ``` fences or add a sentence; take the outermost {...}."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LlmUnavailable("The model did not return JSON.")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as err:
        raise LlmUnavailable(f"The model returned invalid JSON: {err}")


def complete_json(system: str, user: str) -> dict:
    """Send one prompt, get a JSON object back. Raises LlmUnavailable on ANY problem (callers handle it)."""
    if not is_configured():
        raise LlmUnavailable("No LLM configured.")
    try:
        if config.LLM_PROVIDER == "anthropic":
            r = httpx.post("https://api.anthropic.com/v1/messages", timeout=config.LLM_TIMEOUT_SECONDS,
                           headers={"x-api-key": config.LLM_API_KEY, "anthropic-version": "2023-06-01"},
                           json={"model": config.LLM_MODEL or "claude-haiku-5-5", "max_tokens": 1024,
                                 "system": system, "messages": [{"role": "user", "content": user}]})
            r.raise_for_status()
            text = r.json()["content"][0]["text"]
        else:
            groq = config.LLM_PROVIDER == "groq"
            base = config.LLM_BASE_URL or ("https://api.groq.com/openai/v1" if groq else "https://api.openai.com/v1")
            r = httpx.post(f"{base}/chat/completions", timeout=config.LLM_TIMEOUT_SECONDS,
                           headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
                           json={"model": config.LLM_MODEL or ("llama-3.1-8b-instant" if groq else "gpt-4o-mini"), "temperature": 0,
                                 "response_format": {"type": "json_object"},
                                 "messages": [{"role": "system", "content": system},
                                              {"role": "user", "content": user}]})
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as err:
        raise LlmUnavailable(f"LLM call failed: {err}")
    return _extract_json(text)
