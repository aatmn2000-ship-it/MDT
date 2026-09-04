"""Daily reporting, dashboards and safety monitoring (sections 29, 30)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DbSession, RequireDeveloper
from app.core.errors import NotFound
from app.domain.audit import SafetyAlert
from app.domain.enums import SessionStatus
from app.domain.mdt import MdtSession
from app.services import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


class ReportRequest(BaseModel):
    report_date: date | None = None
    institution_id: str | None = None


@router.get("/daily")
async def daily_report(
    db: DbSession,
    principal: RequireDeveloper,
    report_date: date | None = None,
    institution_id: str | None = None,
) -> dict[str, Any]:
    target = report_date or datetime.utcnow().date()
    payload = await analytics.build_report(db, target, institution_id)
    return {"report": payload, "rendered": analytics.render_daily_report(payload)}


@router.post("/daily/generate")
async def generate_report(payload: ReportRequest, db: DbSession, principal: RequireDeveloper) -> dict:
    target = payload.report_date or datetime.utcnow().date()
    report = await analytics.generate_daily_report(db, target, payload.institution_id)
    await db.commit()
    return {"id": report.id, "rendered": report.rendered}


@router.get("/dashboard")
async def dashboard(db: DbSession, principal: RequireDeveloper) -> dict[str, Any]:
    """🟢 Normal / 🟡 Review required / 🔴 Critical."""
    alerts = await analytics.recent_alerts(db, limit=200)
    critical = [a for a in alerts if a.severity == "critical" and not a.acknowledged]
    review = [a for a in alerts if a.severity == "review" and not a.acknowledged]

    blocked = (
        await db.execute(
            select(func.count()).select_from(MdtSession).where(
                MdtSession.status == SessionStatus.BLOCKED.value
            )
        )
    ).scalar_one()
    total = (await db.execute(select(func.count()).select_from(MdtSession))).scalar_one()

    if critical or blocked:
        state, label = "critical", "🔴 Critical"
    elif review:
        state, label = "review", "🟡 Review required"
    else:
        state, label = "normal", "🟢 Normal"

    return {
        "system_status": {"state": state, "label": label},
        "counts": {
            "sessions_total": total,
            "blocked_responses": blocked,
            "critical_alerts": len(critical),
            "review_alerts": len(review),
        },
        "recent_alerts": [
            {
                "id": a.id,
                "severity": a.severity,
                "category": a.category,
                "title": a.title,
                "detail": a.detail,
                "session_id": a.session_id,
                "acknowledged": a.acknowledged,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts[:20]
        ],
    }


@router.get("/alerts")
async def list_alerts(
    db: DbSession, principal: RequireDeveloper, acknowledged: bool | None = None, limit: int = 50
) -> dict:
    alerts = await analytics.recent_alerts(db, limit=limit, acknowledged=acknowledged)
    return {
        "alerts": [
            {
                "id": a.id,
                "severity": a.severity,
                "category": a.category,
                "title": a.title,
                "detail": a.detail,
                "agent_key": a.agent_key,
                "session_id": a.session_id,
                "acknowledged": a.acknowledged,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ]
    }


@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: str, db: DbSession, principal: RequireDeveloper) -> dict:
    alert = await db.get(SafetyAlert, alert_id)
    if alert is None:
        raise NotFound("Alert not found.")
    alert.acknowledged = True
    alert.acknowledged_by = principal.user.id
    await db.commit()
    return {"acknowledged": True, "id": alert_id}


@router.get("/sessions")
async def session_stats(db: DbSession, principal: RequireDeveloper, limit: int = 50) -> dict:
    rows = (
        await db.execute(select(MdtSession).order_by(MdtSession.started_at.desc()).limit(limit))
    ).scalars().all()
    return {
        "sessions": [
            {
                "public_id": s.public_id,
                "status": s.status,
                "safety_outcome": s.safety_outcome,
                "agents": s.requested_agents,
                "escalations": s.escalations_used,
                "metrics": s.metrics,
                "started_at": s.started_at.isoformat(),
                "institution_id": s.institution_id,
            }
            for s in rows
        ]
    }
