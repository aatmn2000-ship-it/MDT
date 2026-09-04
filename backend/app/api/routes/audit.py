"""Audit log access (sections 20, 25)."""
from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession, RequireDeveloper
from app.domain.audit import AuditLog
from app.domain.research import ResearchRecord

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
async def list_audit(
    db: DbSession,
    principal: RequireDeveloper,
    limit: int = 100,
    action: str | None = None,
    resource_type: str | None = None,
) -> dict:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500))
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "entries": [
            {
                "id": row.id,
                "action": row.action,
                "actor_email": row.actor_email,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "severity": row.severity,
                "ip_address": row.ip_address,
                "metadata": row.metadata_,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.get("/actions")
async def list_actions(db: DbSession, principal: RequireDeveloper) -> dict:
    rows = (await db.execute(select(AuditLog.action))).scalars().all()
    return {"actions": sorted(set(rows))}
