from __future__ import annotations

import os
from typing import Any

import anthropic
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

log = structlog.get_logger()

_client: anthropic.Anthropic | None = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _client


@retry(
    retry=retry_if_exception_type(anthropic.RateLimitError),
    wait=wait_exponential(multiplier=1, min=60, max=300),
    stop=stop_after_attempt(3),
)
def chat(
    model: str,
    messages: list[dict[str, Any]],
    max_tokens: int,
    temperature: float = 0.1,
    system: str | None = None,
) -> str:
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if system:
        kwargs["system"] = system

    response = get_client().messages.create(**kwargs)
    log.debug(
        "claude_call",
        model=model,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        cache_read=getattr(response.usage, "cache_read_input_tokens", 0),
        cache_creation=getattr(response.usage, "cache_creation_input_tokens", 0),
    )
    return response.content[0].text
