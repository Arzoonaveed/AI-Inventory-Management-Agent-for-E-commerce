"""LLM client factory for the inventory agent (local / cloud / mixed Ollama).

Model + endpoint + key are resolved by `llm_settings_service.resolve_model`:
the Settings page (SQLite) wins when configured, `.env` is the fallback.
`LLM_MODE` routes the `.env` fallback between the local and cloud Ollama
endpoints so you can switch models without code changes.
"""
from __future__ import annotations

import os

from src.config import AGENT_TEMPERATURE, LLM_CLOUD_MODELS, LLM_LOCAL_TIMEOUT, LLM_TIMEOUT
from src.services.llm_settings_service import resolve_model

LOCAL_BASE_URL = os.getenv("LLM_LOCAL_BASE_URL", "http://localhost:11434/v1")
CLOUD_BASE_URL = os.getenv("LLM_CLOUD_BASE_URL", "https://ollama.com/v1")

# Supported modes: local, cloud, mixed
LLM_MODE = os.getenv("LLM_MODE", "mixed").strip().lower()

# Cache per (model, endpoint, key) so benchmarking can swap models without
# recreating clients, while a Settings change naturally misses the cache.
_model_cache: dict[tuple, object] = {}


def _is_local_url(base_url: str) -> bool:
    url = (base_url or "").lower()
    return "localhost" in url or "127.0.0.1" in url


def _is_cloud_model(name: str) -> bool:
    """Suffix tags route automatically; bare cloud tags can be listed in LLM_CLOUD_MODELS."""
    return name.lower().endswith("-cloud") or name.lower() in LLM_CLOUD_MODELS


def get_chat_model(model_name: str | None = None, temperature: float | None = None):
    """Return a LangChain ChatOpenAI client for the given (or default) model.

    Ollama (local and cloud), Groq and OpenAI all speak the OpenAI wire
    protocol, so one client covers every configured provider.
    ``temperature`` overrides the chat default (benchmarks pass 0).
    """
    cfg = resolve_model(model_name)
    name = (cfg["model"] or "").strip()
    if not name:
        raise RuntimeError("LLM_MODEL is empty. Set it in .env.")
    if LLM_MODE not in {"local", "cloud", "mixed"}:
        raise RuntimeError("Invalid LLM_MODE. Choose local, cloud or mixed.")

    base_url = cfg["base_url"]
    api_key = cfg["api_key"] or ""
    # The .env fallback follows LLM_MODE; explicit DB providers keep their URL.
    if cfg.get("source") == "env":
        if LLM_MODE == "local":
            base_url = LOCAL_BASE_URL
        elif LLM_MODE == "cloud":
            base_url = CLOUD_BASE_URL
        else:
            base_url = CLOUD_BASE_URL if _is_cloud_model(name) else LOCAL_BASE_URL
    if not api_key:
        if _is_local_url(base_url):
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

    local = _is_local_url(base_url)
    client = ChatOpenAI(
        model=name,
        temperature=AGENT_TEMPERATURE if temperature is None else temperature,
        api_key=api_key,
        base_url=base_url,
        timeout=LLM_LOCAL_TIMEOUT if local else LLM_TIMEOUT,
        # Retrying a local timeout just doubles the wait; cloud retries stay on.
        max_retries=0 if local else 2,
        # Qwen3 enables long chain-of-thought by default. The inventory agent
        # needs short tool calls, so disable thinking for local Qwen3 models.
        extra_body={"think": False} if local and name.lower().startswith("qwen3") else None,
    )
    _model_cache[cache_key] = client
    return client
