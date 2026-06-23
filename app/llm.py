"""LLM client — the model that writes the final answer.

Supports Anthropic (Claude) and OpenAI, chosen via LLM_PROVIDER. The rest of
the app only calls ``get_llm().complete(system, messages)`` and stays provider
agnostic.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, List

from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings


class LLM:
    def complete(self, system: str, messages: List[Dict[str, str]]) -> str:  # pragma: no cover
        raise NotImplementedError


class AnthropicLLM(LLM):
    def __init__(self, api_key: str, model: str):
        from anthropic import Anthropic

        self.client = Anthropic(api_key=api_key)
        self.model = model

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def complete(self, system: str, messages: List[Dict[str, str]]) -> str:
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=system,
            messages=messages,
        )
        return "".join(block.text for block in resp.content if block.type == "text").strip()


class OpenAILLM(LLM):
    """OpenAI Chat Completions. Also drives any OpenAI-compatible endpoint
    (such as DeepSeek) when given a ``base_url``."""

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        from openai import OpenAI

        self.client = OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)
        self.model = model

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def complete(self, system: str, messages: List[Dict[str, str]]) -> str:
        full = [{"role": "system", "content": system}, *messages]
        resp = self.client.chat.completions.create(
            model=self.model,
            max_tokens=1024,
            messages=full,
        )
        return (resp.choices[0].message.content or "").strip()


@lru_cache
def get_llm() -> LLM:
    provider = settings.llm_provider

    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("LLM_PROVIDER=openai but OPENAI_API_KEY is not set.")
        return OpenAILLM(settings.openai_api_key, settings.openai_model)

    if provider == "deepseek":
        if not settings.deepseek_api_key:
            raise RuntimeError("LLM_PROVIDER=deepseek but DEEPSEEK_API_KEY is not set.")
        # DeepSeek speaks the OpenAI protocol; we just retarget the base_url.
        return OpenAILLM(
            settings.deepseek_api_key,
            settings.deepseek_model,
            base_url=settings.deepseek_base_url,
        )

    if not settings.anthropic_api_key:
        raise RuntimeError("LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set.")
    return AnthropicLLM(settings.anthropic_api_key, settings.anthropic_model)
