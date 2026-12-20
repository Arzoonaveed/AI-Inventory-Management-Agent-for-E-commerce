"""LLM client factory for the inventory agent (Ollama Cloud / any OpenAI-compatible API).

Model + endpoint + key are resolved by `llm_settings_service.resolve_model`:
the Settings page (SQLite) wins when configured, `.env` is the fallback.
"""
from __future__ import annotations

from src.config import AGENT_TEMPERATURE, LLM_TIMEOUT
from src.services.llm_settings_service import resolve_model

# Cache per (model, endpoint, key) so benchmarking can swap models without
# recreating clients, while a Settings change naturally misses the cache.
_model_cache: dict[tuple, object] = {}


def get_chat_model(model_name: str | None = None, temperature: float | None = None):
    """Return a LangChain ChatOpenAI client for the given (or default) model.

    Ollama Cloud (and Groq, OpenAI, local Ollama) all speak the OpenAI
    wire protocol, so one client covers every configured provider.
    Raises a clear error when no API key is configured (local endpoints
    are allowed to run keyless with a placeholder).
    ``temperature`` overrides the chat default (benchmarks pass 0).
    """
    cfg = resolve_model(model_name)
    name = (cfg["model"] or "").strip()
    base_url = cfg["base_url"]
    api_key = cfg["api_key"] or ""
    if not api_key:
        if "localhost" in base_url or "127.0.0.1" in base_url:
            api_key = "not-needed"  # local Ollama ignores the key
        else:
            raise RuntimeError(
                "No LLM API key configured. Add a provider with an API key in Settings, "
                "or set LLM_API_KEY in .env."
            )
    cache_key = (name, base_url, api_key, temperature)
    if cache_key in _model_cache:
        return _model_cache[cache_key]
    from langchain_openai import ChatOpenAI

    client = ChatOpenAI(
        model=name,
        temperature=AGENT_TEMPERATURE if temperature is None else temperature,
        api_key=api_key,
        base_url=base_url,
        timeout=LLM_TIMEOUT,
        max_retries=2,
    )
    _model_cache[cache_key] = client
    return client
