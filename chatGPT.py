from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None

_openai_client: Any | None = None
_default_model: str = "gpt-3.5-turbo"


def openai_init(
    key: str,
    base_url: str = "",
    default_model: str = "gpt-3.5-turbo",
) -> Any | None:
    """Initialize async OpenAI client if API key and SDK are available."""
    global _openai_client, _default_model
    _default_model = default_model or "gpt-3.5-turbo"

    if not key:
        _openai_client = None
        logger.info("OpenAI API key not configured; /chat command is disabled.")
        return None

    if AsyncOpenAI is None:
        _openai_client = None
        logger.warning("openai package is not installed; /chat command is disabled.")
        return None

    kwargs: dict[str, Any] = {"api_key": key}
    if base_url:
        kwargs["base_url"] = base_url
    _openai_client = AsyncOpenAI(**kwargs)
    return _openai_client


async def request_chatgpt_v1(
    prompt: str,
    model: str | None = None,
    temperature: float = 0.5,
    max_tokens: int = 1000,
    show_all_response: bool = False,
) -> str:
    """Compatibility wrapper routed through chat completions for OpenAI v1+ SDK."""
    target_model = _default_model if model in (None, "", "text-davinci-003") else model
    return await request_chatgpt_v2(
        prompt=prompt,
        model=target_model,
        show_all_response=show_all_response,
        temperature=temperature,
        max_tokens=max_tokens,
    )


async def request_chatgpt_v2(
    prompt: str,
    model: str | None = None,
    show_all_response: bool = False,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    if _openai_client is None:
        return "OpenAI is not configured on this bot instance (missing OPENAI_API_KEY)."

    target_model = model or _default_model
    try:
        logger.info("chatGPT request: model=%s show_all_response=%s", target_model, show_all_response)
        kwargs: dict[str, Any] = {
            "model": target_model,
            "messages": [{"role": "user", "content": prompt}],
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        response = await _openai_client.chat.completions.create(**kwargs)
        if show_all_response:
            return str(response)
        content = response.choices[0].message.content
        return (content or "").strip()
    except Exception as exc:
        logger.exception("OpenAI request failed")
        return f"error: {exc}"
