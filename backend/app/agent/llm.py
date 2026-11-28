"""Groq chat model (via langchain-groq) with retries and an optional fallback model."""

from functools import lru_cache

from langchain_core.language_models import BaseChatModel
from langchain_groq import ChatGroq

from app.core.config import get_settings
from app.core.errors import AppError


def assistant_available() -> bool:
    s = get_settings()
    return bool(s.groq_api_key and s.groq_model)


@lru_cache
def get_llm() -> BaseChatModel:
    s = get_settings()
    if not assistant_available():
        raise AppError(
            "ASSISTANT_UNAVAILABLE",
            "The assistant isn't configured yet (set GROQ_API_KEY and GROQ_MODEL).",
            503,
        )
    primary = ChatGroq(
        model_name=s.groq_model, api_key=s.groq_api_key, temperature=0.2, max_retries=2
    )
    if s.groq_fallback_model:
        fallback = ChatGroq(
            model_name=s.groq_fallback_model, api_key=s.groq_api_key, temperature=0.2, max_retries=1
        )
        return primary.with_fallbacks([fallback])  # type: ignore[return-value]
    return primary
