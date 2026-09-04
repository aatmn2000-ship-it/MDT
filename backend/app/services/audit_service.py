"""Append-only audit logging + developer safety alerts (sections 20, 25, 30)."""
from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.audit import AuditLog, SafetyAlert
from app.domain.enums import Severity


async def record(
    session: AsyncSession,
    *,
    action: str,
    actor_user_id: str | None = None,
    actor_email: str | None = None,
    resource_type: str = "",
    resource_id: str | None = None,
    institution_id: str | None = None,
    severity: str = Severity.INFO.value,
    request: Request | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        institution_id=institution_id,
        severity=severity,
        ip_address=request.client.host if request and request.client else None,
        user_agent=(request.headers.get("user-agent")[:500] if request else None),
        metadata_=metadata or {},
    )
    session.add(entry)
    await session.flush()
    return entry


async def raise_safety_alert(
    session: AsyncSession,
    *,
    category: str,
    title: str,
    detail: str,
    severity: str = Severity.REVIEW.value,
    session_id: str | None = None,
    institution_id: str | None = None,
    agent_key: str | None = None,
) -> SafetyAlert:
    alert = SafetyAlert(
        session_id=session_id,
        institution_id=institution_id,
        agent_key=agent_key,
        category=category,
        severity=severity,
        title=title,
        detail=detail,
    )
    session.add(alert)
    await session.flush()
    return alert
