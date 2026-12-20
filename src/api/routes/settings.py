"""LLM provider/model settings - DB-backed, managed from the Settings page.

The .env values remain the fallback; anything added here is stored in SQLite
and takes precedence. API keys are write-only from the API's perspective:
they are masked on every read and never logged.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from src.services import llm_settings_service as settings

router = APIRouter(prefix="/api", tags=["settings"])


class ProviderPayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(min_length=1, max_length=300)
    api_key: Optional[str] = Field(default=None, max_length=500)


class ModelPayload(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    provider_id: int
    model_name: str = Field(min_length=1, max_length=120)
    label: str = Field(default="", max_length=120)
    is_default: bool = False


@router.get("/settings/llm")
def llm_settings() -> dict:
    active = settings.resolve_model()
    return {
        "providers": settings.list_providers(),
        "models": settings.list_models(),
        "default_model": active["model"],
        "active": {
            "model": active["model"],
            "provider": active["provider"],
            "base_url": active["base_url"],
            "source": active["source"],
            "has_api_key": bool(active["api_key"]),
        },
        "env_fallback": settings.get_env_fallback(),
    }


@router.post("/settings/providers")
def create_provider(payload: ProviderPayload) -> dict:
    try:
        return settings.save_provider(payload.name, payload.base_url, payload.api_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/settings/providers/{provider_id}")
def update_provider(provider_id: int, payload: ProviderPayload) -> dict:
    try:
        return settings.save_provider(payload.name, payload.base_url, payload.api_key,
                                      provider_id=provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/settings/providers/{provider_id}")
def remove_provider(provider_id: int) -> dict:
    if not settings.delete_provider(provider_id):
        raise HTTPException(status_code=404, detail="Provider not found.")
    return {"deleted": True, "provider_id": provider_id}


@router.post("/settings/models")
def create_model(payload: ModelPayload) -> dict:
    try:
        return settings.add_model(payload.provider_id, payload.model_name,
                                  payload.label, payload.is_default)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/settings/models/{model_id}")
def remove_model(model_id: int) -> dict:
    if not settings.delete_model(model_id):
        raise HTTPException(status_code=404, detail="Model not found.")
    return {"deleted": True, "model_id": model_id}


@router.post("/settings/models/{model_id}/default")
def make_default(model_id: int) -> dict:
    try:
        return settings.set_default_model(model_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
