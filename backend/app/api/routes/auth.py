"""Authentication, consent and profile endpoints (sections 17, 18)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentPrincipal, DbSession
from app.core.errors import AuthorizationError, ValidationError
from app.domain.identity import ConsentRecord
from app.services import audit_service, auth_service, consent_service, config_service

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str
    device_id: str | None = None


class RefreshRequest(BaseModel):
    refresh_token: str


class ConsentRequest(BaseModel):
    accepted: list[dict] = Field(default_factory=list)
    app_version: str | None = None


@router.get("/policies")
async def list_policies(db: DbSession) -> dict:
    await consent_service.ensure_default_policies(db)
    return {"policies": await consent_service.current_policies(db)}


@router.post("/login")
async def login(payload: LoginRequest, request: Request, db: DbSession) -> dict:
    state, reason = await config_service.get_system_state(db, None)
    if state == "disabled":
        from app.core.errors import SystemDisabled

        raise SystemDisabled("The platform is currently disabled.", details={"reason": reason})
    user, institution = await auth_service.authenticate(db, payload.email, payload.password, request)
    result = await auth_service.issue_session(db, user, institution, request)
    outstanding = await consent_service.outstanding_policies(db, user.id)
    await db.commit()
    return {**result, "consent_required": bool(outstanding), "outstanding_policies": outstanding}


@router.post("/refresh")
async def refresh(payload: RefreshRequest, db: DbSession) -> dict:
    result = await auth_service.refresh(db, payload.refresh_token)
    await db.commit()
    return result


@router.post("/logout")
async def logout(db: DbSession, principal: CurrentPrincipal) -> dict:
    revoked = await auth_service.revoke_session(db, principal.claims.get("sid", ""), reason="logout")
    await audit_service.record(
        db, action="auth.logout", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=principal.institution.id,
    )
    await db.commit()
    return {"revoked": revoked}


@router.get("/me")
async def me(db: DbSession, principal: CurrentPrincipal) -> dict:
    result = await db.execute(
        select(ConsentRecord).where(ConsentRecord.user_id == principal.user.id)
    )
    records = list(result.scalars().all())
    outstanding = await consent_service.outstanding_policies(db, principal.user.id)
    return {
        "user": auth_service.public_user(principal.user, principal.institution),
        "institution": {
            "id": principal.institution.id,
            "name": principal.institution.name,
            "code": principal.institution.code,
            "status": principal.institution.status,
            "access_expires_at": principal.institution.access_expires_at.isoformat()
            if principal.institution.access_expires_at
            else None,
        },
        "consent": consent_service.consent_state(records),
        "consent_required": bool(outstanding),
        "outstanding_policies": outstanding,
        "config": await config_service.effective_config(db, principal.institution.id),
    }


@router.post("/consent")
async def accept_consent(payload: ConsentRequest, db: DbSession, principal: CurrentPrincipal) -> dict:
    if not payload.accepted:
        raise ValidationError("At least one policy acceptance is required.")
    records = await consent_service.accept_policies(
        db,
        user_id=principal.user.id,
        institution_id=principal.institution.id,
        accepted=payload.accepted,
        app_version=payload.app_version,
    )
    outstanding = await consent_service.outstanding_policies(db, principal.user.id)
    await db.commit()
    return {
        "accepted": [{"policy_key": r.policy_key, "policy_version": r.policy_version} for r in records],
        "consent_required": bool(outstanding),
        "outstanding_policies": outstanding,
    }


@router.get("/sessions")
async def my_sessions(db: DbSession, principal: CurrentPrincipal) -> dict:
    """Visible only to developers/admins for their own account governance."""
    if not principal.has_role("developer", "institution_admin", "super_admin"):
        raise AuthorizationError("Not available for this account.")
    return {"session_id": principal.claims.get("sid"), "roles": principal.roles}
