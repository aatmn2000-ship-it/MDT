"""Health and configuration visibility."""
from __future__ import annotations

from fastapi import APIRouter

from app.core.config import Settings, get_settings
from app.core.versions import version_manifest
from app.services.prompt_registry import get_prompt_registry

settings: Settings = get_settings()
router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "environment": settings.environment}


@router.get("/health/config")
async def health_config() -> dict:
    """Tells an operator exactly what is configured — never returns secrets."""
    registry = get_prompt_registry()
    return {
        "model_provider": settings.model_provider,
        "model_provider_configured": settings.model_provider_configured,
        "model_name": settings.model_name,
        "has_base_url": bool(settings.model_base_url),
        "safety_agent_enabled": settings.safety_agent_enabled,
        "evaluation_layer_enabled": settings.evaluation_layer_enabled,
        "lmarena_enabled": settings.lmarena_enabled,
        "database": settings.database_url.split("://")[0],
        "versions": version_manifest(),
        "prompt_template_count": len(registry.versions()),
        "store_raw_clinical_text": settings.store_raw_clinical_text,
    }
