"""Central LLM model registry.

One place that answers: which models are configured, which provider owns
them, what endpoint they use, whether a parameter size is actually verified,
and whether a model is academically eligible (< 120B parameters).

The registry never guesses parameter sizes. A size is only reported when a
provider returns it (for example Ollama's ``/api/show`` details) or the
caller supplies explicit verified metadata. Otherwise the model is marked
``unverified``.
"""
from __future__ import annotations

import re
import time
from typing import Any, Optional

import httpx

from src.config import LLM_BENCHMARK_MODELS, LLM_MODEL
from src.services.llm_settings_service import (
    get_env_fallback,
    is_local_url,
    list_models,
    list_providers,
    resolve_model,
)

ACADEMIC_PARAMETER_LIMIT_B = 120.0
_PARAM_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*([BMK])", re.IGNORECASE)
_CACHE_TTL_SECONDS = 300.0
_metadata_cache: dict[tuple[str, str], tuple[float, dict]] = {}


def parse_parameter_size(value: Any) -> Optional[float]:
    """Parse provider metadata such as ``3.2B`` into 3.2 (billions).

    Returns None when the value is missing or unparseable - never a guess.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return round(number / 1e9, 6) if number > 1000 else number
    text = str(value).strip()
    if not text:
        return None
    match = _PARAM_RE.search(text)
    if not match:
        if text.isdigit():
            return round(int(text) / 1e9, 6)
        return None
    number = float(match.group(1))
    unit = match.group(2).upper()
    if unit == "M":
        return round(number / 1000.0, 6)
    if unit == "K":
        return round(number / 1_000_000.0, 6)
    return number


def academic_eligibility(parameter_billions: Optional[float]) -> str:
    if parameter_billions is None:
        return "unverified"
    return "eligible" if parameter_billions < ACADEMIC_PARAMETER_LIMIT_B else "ineligible"


def _ollama_root(base_url: str) -> str:
    url = (base_url or "").rstrip("/")
    if url.endswith("/v1"):
        url = url[:-3]
    return url


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def _get_json(url: str, api_key: str = "", timeout: float = 4.0) -> Any:
    with httpx.Client(timeout=timeout) as client:
        response = client.get(url, headers=_headers(api_key))
        response.raise_for_status()
        return response.json()


def _post_json(url: str, payload: dict, api_key: str = "", timeout: float = 4.0) -> Any:
    with httpx.Client(timeout=timeout) as client:
        response = client.post(url, json=payload, headers=_headers(api_key))
        response.raise_for_status()
        return response.json()


def _installed_model_names(base_url: str, api_key: str) -> list[str]:
    """Model ids exposed by the provider, using Ollama tags when available."""
    if is_local_url(base_url):
        try:
            data = _get_json(f"{_ollama_root(base_url)}/api/tags", api_key)
            return [str(m.get("name") or m.get("model") or "") for m in (data.get("models") or []) if m]
        except Exception:
            pass
    data = _get_json(f"{(base_url or '').rstrip('/')}/models", api_key)
    return [str(m.get("id") or "") for m in (data.get("data") or []) if m]


def _parameter_metadata(base_url: str, api_key: str, model_name: str) -> dict:
    """Provider-reported parameter metadata, cached briefly.

    Only Ollama currently exposes this. Other providers return unverified.
    """
    key = (base_url or "", model_name or "")
    cached = _metadata_cache.get(key)
    now = time.time()
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]
    meta = {
        "parameter_count_billions": None,
        "parameter_size_text": "",
        "parameter_size_source": "unverified",
        "parameter_size_verified": False,
    }
    if is_local_url(base_url):
        try:
            data = _post_json(
                f"{_ollama_root(base_url)}/api/show",
                {"model": model_name},
                api_key,
            )
            details = data.get("details") or {}
            raw = details.get("parameter_size")
            if raw is None:
                info = data.get("model_info") or {}
                raw = info.get("general.parameter_size") or info.get("general.parameter_count")
            size = parse_parameter_size(raw)
            if size is not None:
                meta.update({
                    "parameter_count_billions": size,
                    "parameter_size_text": str(raw),
                    "parameter_size_source": "ollama /api/show",
                    "parameter_size_verified": True,
                })
        except Exception:
            pass
    _metadata_cache[key] = (now, meta)
    return meta


def _entry(
    model_name: str,
    provider: str,
    base_url: str,
    source: str,
    model_id: Optional[int] = None,
    label: str = "",
    parameter: Optional[dict] = None,
) -> dict:
    meta = parameter or {
        "parameter_count_billions": None,
        "parameter_size_text": "",
        "parameter_size_source": "unverified",
        "parameter_size_verified": False,
    }
    size = meta.get("parameter_count_billions")
    return {
        "model_name": model_name,
        "provider": provider,
        "base_url": base_url,
        "is_local": is_local_url(base_url),
        "source": source,
        "model_id": model_id,
        "label": label,
        **meta,
        "academic_eligibility": academic_eligibility(size),
        "academic_limit_b": ACADEMIC_PARAMETER_LIMIT_B,
    }


def registry_models(verify: bool = False) -> list[dict]:
    """All configured models from the DB plus the .env benchmark fallback.

    With ``verify=True`` it also asks each provider for installed models and
    parameter metadata. That performs network requests, so the default is
    offline and fast for the Chat model picker.
    """
    providers = list_providers()
    provider_by_name = {p["name"]: p for p in providers}
    entries: list[dict] = []
    seen: set[str] = set()

    for model in list_models():
        provider = provider_by_name.get(model["provider_name"]) or {}
        base_url = provider.get("base_url", "")
        parameter = _parameter_metadata(base_url, provider.get("api_key", ""), model["model_name"]) if verify else None
        entries.append(_entry(
            model["model_name"], model["provider_name"], base_url, "database",
            model_id=model["model_id"], label=model["label"], parameter=parameter,
        ))
        seen.add(model["model_name"])

    for name in [*LLM_BENCHMARK_MODELS, LLM_MODEL]:
        if not name or name in seen:
            continue
        cfg = resolve_model(name)
        parameter = _parameter_metadata(cfg["base_url"], cfg.get("api_key", ""), name) if verify else None
        entries.append(_entry(name, cfg["provider"], cfg["base_url"], cfg["source"], parameter=parameter))
        seen.add(name)
    return entries


def verify_model(model_name: str) -> dict:
    """Connectivity + availability + parameter metadata for one model.

    Never returns or logs the provider API key.
    """
    cfg = resolve_model(model_name)
    base_url = cfg["base_url"]
    api_key = cfg.get("api_key", "")
    result = {
        "model_name": cfg["model"],
        "provider": cfg["provider"],
        "base_url": base_url,
        "is_local": is_local_url(base_url),
        "reachable": False,
        "available": False,
        "installed_models": [],
        "error": "",
        **_parameter_metadata(base_url, api_key, cfg["model"]),
    }
    try:
        names = _installed_model_names(base_url, api_key)
        result["reachable"] = True
        result["installed_models"] = names
        result["available"] = cfg["model"] in names
    except Exception as exc:
        result["error"] = str(exc)
    result["academic_eligibility"] = academic_eligibility(result.get("parameter_count_billions"))
    result["academic_limit_b"] = ACADEMIC_PARAMETER_LIMIT_B
    return result


def default_model_entry() -> dict:
    cfg = resolve_model()
    return _entry(cfg["model"], cfg["provider"], cfg["base_url"], cfg["source"])


def env_defaults() -> dict:
    return get_env_fallback()


__all__ = [
    "ACADEMIC_PARAMETER_LIMIT_B",
    "parse_parameter_size",
    "academic_eligibility",
    "registry_models",
    "verify_model",
    "default_model_entry",
    "env_defaults",
]
