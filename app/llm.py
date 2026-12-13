"""LLM factory with Gemini primary + fallback model and safe text extraction."""

from __future__ import annotations

from typing import Any, TypeVar

from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from app.config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)


class LLMConfigError(RuntimeError):
    """Raised when the required LLM API key is missing."""


def _build_gemini_chat(
    model_name: str,
    api_key: str,
    temperature: float = 0.0,
) -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=model_name,
        api_key=api_key,
        temperature=temperature,
    )


def get_resilient_llm(
    settings: Settings | None = None,
    temperature: float = 0.0,
) -> Runnable[Any, Any]:
    """Return primary Gemini model with an automatic fallback model."""
    cfg = settings or get_settings()
    api_key = cfg.gemini_api_key.strip()
    if not api_key or api_key.startswith("your_"):
        raise LLMConfigError("Missing GEMINI_API_KEY in environment (.env).")

    primary = _build_gemini_chat(cfg.primary_model, api_key, temperature=temperature)
    fallback = _build_gemini_chat(cfg.fallback_model, api_key, temperature=temperature)
    return primary.with_fallbacks([fallback])


def get_structured_llm(
    schema: type[T],
    settings: Settings | None = None,
    temperature: float = 0.0,
) -> Runnable[Any, T]:
    """Return a structured-output runnable with primary + fallback model."""
    cfg = settings or get_settings()
    api_key = cfg.gemini_api_key.strip()
    if not api_key or api_key.startswith("your_"):
        raise LLMConfigError("Missing GEMINI_API_KEY in environment (.env).")

    primary = _build_gemini_chat(
        cfg.primary_model, api_key, temperature=temperature
    ).with_structured_output(schema)
    fallback = _build_gemini_chat(
        cfg.fallback_model, api_key, temperature=temperature
    ).with_structured_output(schema)
    return primary.with_fallbacks([fallback])


def extract_text(content: Any) -> str:
    """Normalize string or list-of-blocks message content into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "\n".join(p for p in parts if p).strip()
    return str(content or "")
