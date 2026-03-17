from __future__ import annotations

import os

from langchain_openai import ChatOpenAI


def make_openrouter_model(model_id: str, max_tokens: int = 2048) -> ChatOpenAI:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("Missing required environment variable: OPENROUTER_API_KEY")

    default_headers = {}
    referer = os.getenv("OPENROUTER_REFERER")
    title = os.getenv("OPENROUTER_TITLE")
    if referer:
        default_headers["HTTP-Referer"] = referer
    if title:
        default_headers["X-Title"] = title

    return ChatOpenAI(
        model=model_id,
        openai_api_key=api_key,
        openai_api_base="https://openrouter.ai/api/v1",
        temperature=0.3,
        max_tokens=max_tokens,
        default_headers=default_headers,
    )


class LazyOpenRouterModel:
    def __init__(self, model_id: str, max_tokens: int = 2048) -> None:
        self.model_id = model_id
        self.max_tokens = max_tokens
        self._client: ChatOpenAI | None = None

    def _resolve(self) -> ChatOpenAI:
        if self._client is None:
            self._client = make_openrouter_model(self.model_id, max_tokens=self.max_tokens)
        return self._client

    def invoke(self, *args, **kwargs):
        return self._resolve().invoke(*args, **kwargs)

    async def ainvoke(self, *args, **kwargs):
        return await self._resolve().ainvoke(*args, **kwargs)

    def __getattr__(self, item):
        return getattr(self._resolve(), item)


supervisor_model = LazyOpenRouterModel("anthropic/claude-opus-4-5", max_tokens=4096)
discovery_model = LazyOpenRouterModel("anthropic/claude-sonnet-4-6")
analysis_model = LazyOpenRouterModel("anthropic/claude-sonnet-4-6")
output_model = LazyOpenRouterModel("anthropic/claude-sonnet-4-6", max_tokens=4096)
