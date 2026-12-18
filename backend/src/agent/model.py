"""Builds the Strands model from MODEL_PROVIDER / MODEL_ID / MODEL_API_KEY.

Default: Google Gemini through Strands' native GeminiModel (extra: strands-agents[gemini]).
Other providers need their Strands extra installed (anthropic, openai, litellm); Bedrock uses
the Lambda's IAM role and needs no key. Anything missing raises ModelUnavailable, and the
checker then decides with the rules alone.
"""

from __future__ import annotations

import os
from typing import Any

#: The agent must answer within this (enforced by the caller), or the rules decide. HTTP clients get the
#: same limit where allowed. AGENT_TIMEOUT_S overrides it, between 3 and 50 s (the checker Lambda has 60 s).
AGENT_TIMEOUT_S = 8.0
#: The Gemini API rejects client deadlines under 10 s. The 8 s answer limit above still holds.
GEMINI_MIN_TIMEOUT_S = 10.0

DEFAULT_MODEL_IDS = {
    "gemini": "gemini-3.5-flash-lite",
    "bedrock": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
    "anthropic": "claude-haiku-4-5",
    "openai": "gpt-4o-mini",
    "litellm": "gemini/gemini-3.5-flash-lite",
}
KEY_FALLBACKS = {"gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY")}


class ModelUnavailable(Exception):
    """No usable model: missing key, unknown provider or the provider package isn't installed."""


def provider_name() -> str:
    return (os.environ.get("MODEL_PROVIDER") or "gemini").strip().lower()


def api_key(provider: str) -> str | None:
    for name in ("MODEL_API_KEY", *KEY_FALLBACKS.get(provider, ())):
        value = (os.environ.get(name) or "").strip()
        if value:
            return value
    return None


def agent_timeout_s() -> float:
    try:
        value = float((os.environ.get("AGENT_TIMEOUT_S") or "").strip() or AGENT_TIMEOUT_S)
    except ValueError:
        return AGENT_TIMEOUT_S
    return min(50.0, max(3.0, value))


def _gemini_thinking() -> dict[str, Any]:
    """Escalation is a small judgement call: keep "thinking" minimal so each step answers fast.
    GEMINI_THINKING overrides (minimal, low, medium, high; "default" leaves the model's own)."""
    level = (os.environ.get("GEMINI_THINKING") or "minimal").strip().lower()
    return {} if level == "default" else {"thinking_config": {"thinking_level": level}}


def build_model() -> Any:
    provider = provider_name()
    model_id = (os.environ.get("MODEL_ID") or "").strip() or DEFAULT_MODEL_IDS.get(provider)
    if provider not in DEFAULT_MODEL_IDS:
        raise ModelUnavailable(f"unknown MODEL_PROVIDER {provider!r}")
    key = api_key(provider)
    if provider != "bedrock" and not key:
        raise ModelUnavailable(f"no API key for {provider} (set MODEL_API_KEY)")
    timeout_s = agent_timeout_s()
    try:
        if provider == "gemini":
            from strands.models.gemini import GeminiModel

            return GeminiModel(
                client_args={"api_key": key, "http_options": {"timeout": int(max(timeout_s, GEMINI_MIN_TIMEOUT_S) * 1000)}},
                model_id=model_id,
                params={"temperature": 0.3, **_gemini_thinking()},
            )
        if provider == "bedrock":
            from botocore.config import Config
            from strands.models.bedrock import BedrockModel

            return BedrockModel(
                model_id=model_id,
                temperature=0.3,
                boto_client_config=Config(read_timeout=timeout_s, connect_timeout=3, retries={"max_attempts": 1}),
            )
        if provider == "anthropic":
            from strands.models.anthropic import AnthropicModel

            return AnthropicModel(
                client_args={"api_key": key, "timeout": timeout_s, "max_retries": 0},
                model_id=model_id,
                max_tokens=600,
                params={"temperature": 0.3, **_gemini_thinking()},
            )
        if provider == "openai":
            from strands.models.openai import OpenAIModel

            return OpenAIModel(
                client_args={"api_key": key, "timeout": timeout_s, "max_retries": 0},
                model_id=model_id,
                params={"temperature": 0.3, **_gemini_thinking()},
            )
        from strands.models.litellm import LiteLLMModel

        return LiteLLMModel(client_args={"api_key": key, "timeout": timeout_s}, model_id=model_id, params={"temperature": 0.3})
    except ImportError as err:
        raise ModelUnavailable(f"{provider} support isn't installed ({err.name})") from err
