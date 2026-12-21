"""Central model registry endpoints (read-only, no secrets)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.services import model_registry

router = APIRouter(prefix="/api/models", tags=["models"])


class VerifyModelPayload(BaseModel):
    model: str = Field(min_length=1, max_length=200)


@router.get("")
def models(verify: bool = False) -> dict:
    """Configured models with provider metadata and academic eligibility.

    ``verify=true`` additionally contacts providers (installed list + parameter
    metadata) and can be slower; the default is offline.
    """
    return {
        "models": model_registry.registry_models(verify=verify),
        "default": model_registry.default_model_entry(),
        "env_fallback": model_registry.env_defaults(),
        "academic_limit_b": model_registry.ACADEMIC_PARAMETER_LIMIT_B,
    }


@router.post("/verify")
def verify(payload: VerifyModelPayload) -> dict:
    try:
        return model_registry.verify_model(payload.model)
    except Exception as exc:  # provider/network failure is reported, not hidden
        raise HTTPException(status_code=502, detail=f"Model verification failed: {exc}") from exc
