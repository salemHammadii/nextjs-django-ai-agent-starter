"""LLM client factory (LiteLLM: one code path for every provider)."""
import logging
from typing import Any

from langchain_litellm import ChatLiteLLM

from app.config import Settings

logger = logging.getLogger(__name__)


def build_llm(settings: Settings) -> ChatLiteLLM:
    kwargs: dict[str, Any] = {
        "model": settings.llm_model,
        "streaming": True,
        # Real provider timeout. Without it a 429 with retries can keep the SSE
        # stream open longer than Django's relay timeout.
        "request_timeout": settings.llm_timeout_seconds,
        # No retry / fallback: the error comes back fast and readable.
        "max_retries": 0,
        "fallbacks": [],
    }
    if settings.llm_api_key:
        kwargs["api_key"] = settings.llm_api_key
    if settings.llm_api_base:
        kwargs["api_base"] = settings.llm_api_base
    if settings.max_tokens:
        kwargs["max_tokens"] = settings.max_tokens

    logger.info("LLM configured: model=%s api_base=%s", settings.llm_model, settings.llm_api_base or "(provider default)")
    return ChatLiteLLM(**kwargs)
