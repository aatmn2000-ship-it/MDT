"""Remote configuration endpoints (sections 4, 23, 30, 31)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.api.deps import CurrentPrincipal, DbSession, RequireDeveloper
from app.services import audit_service, config_service

router = APIRouter(prefix="/config", tags=["configuration"])


class FlagUpdate(BaseModel):
    key: str
    enabled: bool
    institution_id: str | None = None
    note: str | None = None


class SystemStateUpdate(BaseModel):
    state: str = Field(pattern="^(active|degraded|disabled)$")
    reason: str | None = None
    institution_id: str | None = None


@router.get("")
async def client_config(db: DbSession, principal: CurrentPrincipal) -> dict:
    """The only configuration a client ever receives (read-only)."""
    return await config_service.effective_config(db, principal.institution.id)


@router.get("/flags")
async def list_flags(
    db: DbSession,
    principal: RequireDeveloper,
    institution_id: str | None = None,
) -> dict:
    flags = await config_service.list_flags(db, institution_id)
    return {
        "flags": [
            {
                "key": f.key,
                "scope": f.scope,
                "institution_id": f.institution_id,
                "enabled": f.enabled,
                "note": f.note,
                "updated_at": f.updated_at.isoformat(),
            }
            for f in flags
        ]
    }


@router.put("/flags")
async def set_flag(payload: FlagUpdate, db: DbSession, principal: RequireDeveloper, request: Request) -> dict:
    flag = await config_service.set_flag(
        db,
        payload.key,
        payload.enabled,
        institution_id=payload.institution_id,
        actor_id=principal.user.id,
        note=payload.note,
    )
    await audit_service.record(
        db, action="config.flag_updated", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=principal.institution.id,
        resource_type="feature_flag", resource_id=flag.key, severity="review", request=request,
        metadata={"enabled": flag.enabled, "scope": flag.scope},
    )
    await db.commit()
    return {"key": flag.key, "enabled": flag.enabled, "scope": flag.scope}


@router.get("/system-state")
async def get_state(db: DbSession, principal: RequireDeveloper, institution_id: str | None = None) -> dict:
    state, reason = await config_service.get_system_state(db, institution_id)
    return {"state": state, "reason": reason}


@router.put("/system-state")
async def set_state(
    payload: SystemStateUpdate, db: DbSession, principal: RequireDeveloper, request: Request
) -> dict:
    row = await config_service.set_system_state(
        db,
        payload.state,
        institution_id=payload.institution_id,
        actor_id=principal.user.id,
        reason=payload.reason,
    )
    await audit_service.record(
        db, action="config.system_state_changed", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=principal.institution.id,
        resource_type="system_status", resource_id=payload.state,
        severity="critical" if payload.state == "disabled" else "review", request=request,
        metadata={"reason": payload.reason, "scope": row.scope},
    )
    await db.commit()
    return {"state": row.state, "reason": row.reason, "scope": row.scope}
