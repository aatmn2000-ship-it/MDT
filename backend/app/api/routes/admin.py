"""Institution and user administration (sections 17, 20, 23, 24)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DbSession, RequireDeveloper
from app.core.errors import NotFound, ValidationError
from app.core.ids import new_uuid
from app.domain.enums import UserStatus
from app.domain.identity import Institution, User
from app.services import audit_service, auth_service

router = APIRouter(prefix="/admin", tags=["admin"])


class InstitutionCreate(BaseModel):
    name: str
    code: str = Field(min_length=2, max_length=64)
    email_domains: list[str] = Field(default_factory=list)
    access_expires_at: str | None = None


class InstitutionUpdate(BaseModel):
    name: str | None = None
    status: str | None = None
    email_domains: list[str] | None = None
    access_expires_at: str | None = None


class UserCreate(BaseModel):
    institution_id: str
    email: str
    full_name: str = ""
    password: str | None = None
    roles: list[str] = Field(default_factory=lambda: ["user"])
    status: str = UserStatus.ACTIVE.value


class UserUpdate(BaseModel):
    status: str | None = None
    roles: list[str] | None = None
    access_expires_at: str | None = None


@router.get("/institutions")
async def list_institutions(db: DbSession, principal: RequireDeveloper) -> dict:
    rows = (await db.execute(select(Institution))).scalars().all()
    return {
        "institutions": [
            {
                "id": i.id,
                "name": i.name,
                "code": i.code,
                "email_domains": i.email_domains,
                "status": i.status,
                "access_expires_at": i.access_expires_at.isoformat() if i.access_expires_at else None,
            }
            for i in rows
        ]
    }


@router.post("/institutions")
async def create_institution(
    payload: InstitutionCreate, db: DbSession, principal: RequireDeveloper, request: Request
) -> dict:
    existing = (
        await db.execute(select(Institution).where(Institution.code == payload.code))
    ).scalar_one_or_none()
    if existing is not None:
        raise ValidationError("Institution code already exists.")
    institution = Institution(
        id=new_uuid(),
        name=payload.name,
        code=payload.code,
        email_domains=[d.lower() for d in payload.email_domains],
    )
    db.add(institution)
    await db.flush()
    await audit_service.record(
        db, action="institution.created", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=institution.id,
        resource_type="institution", resource_id=institution.id, request=request,
        metadata={"code": institution.code},
    )
    await db.commit()
    return {"id": institution.id, "code": institution.code}


@router.patch("/institutions/{institution_id}")
async def update_institution(
    institution_id: str,
    payload: InstitutionUpdate,
    db: DbSession,
    principal: RequireDeveloper,
    request: Request,
) -> dict:
    institution = await db.get(Institution, institution_id)
    if institution is None:
        raise NotFound("Institution not found.")
    changes = payload.model_dump(exclude_none=True)
    for key, value in changes.items():
        setattr(institution, key, value)
    await audit_service.record(
        db, action="institution.updated", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=institution.id,
        resource_type="institution", resource_id=institution_id, severity="review",
        request=request, metadata=changes,
    )
    if changes.get("status") in ("disabled", "suspended"):
        # Section 24: disabling an institution kills its active sessions.
        users = (await db.execute(select(User).where(User.institution_id == institution_id))).scalars().all()
        revoked = 0
        for user in users:
            revoked += await auth_service.revoke_user_sessions(db, user.id, reason="institution_disabled")
        changes["sessions_revoked"] = revoked
    await db.commit()
    return {"id": institution.id, "changes": changes}


@router.get("/users")
async def list_users(db: DbSession, principal: RequireDeveloper, institution_id: str | None = None) -> dict:
    stmt = select(User).order_by(User.email)
    if institution_id:
        stmt = stmt.where(User.institution_id == institution_id)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "roles": u.roles,
                "status": u.status,
                "institution_id": u.institution_id,
                "access_expires_at": u.access_expires_at.isoformat() if u.access_expires_at else None,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
            for u in rows
        ]
    }


@router.post("/users")
async def create_user_endpoint(
    payload: UserCreate, db: DbSession, principal: RequireDeveloper, request: Request
) -> dict:
    institution = await db.get(Institution, payload.institution_id)
    if institution is None:
        raise NotFound("Institution not found.")
    user = await auth_service.create_user(
        db,
        institution=institution,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        roles=payload.roles,
        status=payload.status,
        actor_id=principal.user.id,
    )
    await db.commit()
    return {"id": user.id, "email": user.email, "roles": user.roles}


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str, payload: UserUpdate, db: DbSession, principal: RequireDeveloper, request: Request
) -> dict:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    changes = payload.model_dump(exclude_none=True)
    for key, value in changes.items():
        setattr(user, key, value)
    if changes.get("status") in (UserStatus.DISABLED.value, UserStatus.SUSPENDED.value):
        revoked = await auth_service.revoke_user_sessions(db, user.id, reason="user_disabled")
        changes["sessions_revoked"] = revoked
    await audit_service.record(
        db, action="user.updated", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=user.institution_id,
        resource_type="user", resource_id=user_id, severity="review", request=request,
        metadata=changes,
    )
    await db.commit()
    return {"id": user.id, "changes": changes}


@router.post("/users/{user_id}/revoke-sessions")
async def revoke_sessions(user_id: str, db: DbSession, principal: RequireDeveloper, request: Request) -> dict:
    count = await auth_service.revoke_user_sessions(db, user_id, reason="revoked_by_admin")
    await audit_service.record(
        db, action="user.sessions_revoked", actor_user_id=principal.user.id,
        actor_email=principal.user.email, resource_type="user", resource_id=user_id,
        severity="review", request=request, metadata={"revoked": count},
    )
    await db.commit()
    return {"revoked": count}
