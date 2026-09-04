"""Daily developer report and safety monitoring (sections 29, 30)."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_uuid
from app.domain.audit import SafetyAlert
from app.domain.enums import SessionStatus
from app.domain.mdt import Feedback, MdtSession
from app.domain.research import DailyReport


async def build_report(
    db: AsyncSession, report_date: date, institution_id: str | None = None
) -> dict[str, Any]:
    start = datetime.combine(report_date, datetime.min.time())
    end = start + timedelta(days=1)

    base = select(MdtSession).where(
        MdtSession.started_at >= start, MdtSession.started_at < end
    )
    if institution_id:
        base = base.where(MdtSession.institution_id == institution_id)
    sessions = (await db.execute(base)).scalars().all()

    specialty_counter: Counter[str] = Counter()
    status_counter: Counter[str] = Counter()
    type_counter: Counter[str] = Counter()
    safety_counter: Counter[str] = Counter()
    disagreement_total = 0
    escalation_total = 0
    agents_per_session = 0
    tokens_in = tokens_out = latency = 0
    cost = 0.0
    blocked = 0
    hallucination_reports = 0

    for session in sessions:
        status_counter[session.status] += 1
        type_counter[session.session_type] += 1
        safety_counter[session.safety_outcome or "none"] += 1
        specialty_counter.update(session.requested_agents or [])
        agents_per_session += len(session.requested_agents or [])
        metrics = session.metrics or {}
        disagreement_total += int(metrics.get("disagreements_recorded", 0))
        escalation_total += int(session.escalations_used or 0)
        tokens_in += int(session.tokens_in or 0)
        tokens_out += int(session.tokens_out or 0)
        latency += int(session.latency_ms or 0)
        cost += float(session.estimated_cost_usd or 0.0)
        if session.status == SessionStatus.BLOCKED.value:
            blocked += 1
        hallucination_reports += len((session.safety_review or {}).get("suspected_fabrications", []))

    total = len(sessions)
    disagreements_clinically_important = sum(
        len(
            [
                d
                for d in (s.leader_decision or {}).get("areas_of_disagreement", [])
                if d.get("clinically_important")
            ]
        )
        for s in sessions
    )

    feedback_rows = (await db.execute(select(Feedback))).scalars().all()
    useful_yes = sum(1 for f in feedback_rows if f.useful is True)
    useful_no = sum(1 for f in feedback_rows if f.useful is False)
    feedback_categories: Counter[str] = Counter()
    for f in feedback_rows:
        feedback_categories.update(f.categories or [])

    alerts = (
        await db.execute(
            select(SafetyAlert).where(SafetyAlert.created_at >= start, SafetyAlert.created_at < end)
        )
    ).scalars().all()
    alert_counter: Counter[str] = Counter(a.severity for a in alerts)

    leader_disagreement_rate = (
        round(disagreements_clinically_important / total, 3) if total else 0.0
    )

    payload: dict[str, Any] = {
        "date": report_date.isoformat(),
        "institution_id": institution_id,
        "sessions": {
            "total": total,
            "medical_questions": type_counter.get("medical_question", 0),
            "clinical_scenarios": type_counter.get("clinical_scenario", 0),
            "completed": status_counter.get(SessionStatus.COMPLETED.value, 0),
            "blocked": blocked,
            "stopped": status_counter.get(SessionStatus.STOPPED.value, 0),
            "failed": status_counter.get(SessionStatus.FAILED.value, 0),
        },
        "usage": {
            "average_agents_per_session": round(agents_per_session / total, 2) if total else 0.0,
            "average_discussion_rounds": round(sum(s.rounds_completed or 0 for s in sessions) / total, 2) if total else 0.0,
            "escalations": escalation_total,
            "most_frequent_specialties": specialty_counter.most_common(5),
        },
        "quality": {
            "disagreements_recorded": disagreement_total,
            "clinically_important_disagreements": disagreements_clinically_important,
            "leader_disagreement_rate": leader_disagreement_rate,
            "safety_outcomes": dict(safety_counter),
            "potential_hallucination_reports": hallucination_reports,
        },
        "safety": {
            "alerts_by_severity": dict(alert_counter),
            "critical_categories": Counter(
                a.category for a in alerts if a.severity == "critical"
            ).most_common(5),
            "blocked_responses": blocked,
        },
        "feedback": {
            "useful_yes": useful_yes,
            "useful_no": useful_no,
            "categories": dict(feedback_categories),
        },
        "cost": {
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "average_latency_ms": round(latency / total) if total else 0,
            "estimated_cost_usd": round(cost, 4),
        },
    }
    payload["risk_level"] = (
        "critical"
        if alert_counter.get("critical", 0) > 0 or blocked > 0
        else ("review" if alert_counter.get("review", 0) > 5 else "normal")
    )
    return payload


def render_daily_report(payload: dict[str, Any]) -> str:
    sessions = payload["sessions"]
    usage = payload["usage"]
    quality = payload["quality"]
    safety = payload["safety"]
    feedback = payload["feedback"]
    cost = payload["cost"]
    lines = [
        "DAILY MDT AI REPORT",
        f"Date: {payload['date']}",
        f"Institution: {payload.get('institution_id') or 'ALL'}",
        f"Risk level: {payload['risk_level'].upper()}",
        "",
        f"Total sessions: {sessions['total']}",
        f"  Medical questions:   {sessions['medical_questions']}",
        f"  Clinical scenarios:  {sessions['clinical_scenarios']}",
        f"  Completed:           {sessions['completed']}",
        f"  Blocked by safety:   {sessions['blocked']}",
        f"  Stopped/escalated:   {sessions['stopped']}",
        f"  Failed:              {sessions['failed']}",
        "",
        f"Average agents/session: {usage['average_agents_per_session']}",
        f"Average rounds:         {usage['average_discussion_rounds']}",
        f"Escalation rounds used: {usage['escalations']}",
        f"Top specialties:        {', '.join(f'{k} ({v})' for k, v in usage['most_frequent_specialties']) or '-'}",
        "",
        f"Disagreements recorded:            {quality['disagreements_recorded']}",
        f"Clinically important disagreements:{quality['clinically_important_disagreements']}",
        f"Leader disagreement rate:          {quality['leader_disagreement_rate']}",
        f"Safety outcomes:                   {quality['safety_outcomes']}",
        f"Potential hallucination reports:   {quality['potential_hallucination_reports']}",
        "",
        f"Safety alerts: {safety['alerts_by_severity']}",
        f"Critical categories: {', '.join(f'{k} ({v})' for k, v in safety['critical_categories']) or '-'}",
        "",
        f"User feedback: 👍 {feedback['useful_yes']} / 👎 {feedback['useful_no']}  {feedback['categories'] or ''}",
        "",
        f"Tokens: {cost['tokens_in']} in / {cost['tokens_out']} out",
        f"Average latency: {cost['average_latency_ms']} ms",
        f"Estimated cost: ${cost['estimated_cost_usd']}",
        "",
        "No patient-identifiable data is included in this report.",
    ]
    return "\n".join(lines)


async def generate_daily_report(
    db: AsyncSession, report_date: date, institution_id: str | None = None
) -> DailyReport:
    payload = await build_report(db, report_date, institution_id)
    report = DailyReport(
        id=new_uuid(),
        report_date=report_date,
        institution_id=institution_id,
        payload=payload,
        rendered=render_daily_report(payload),
    )
    db.add(report)
    await db.flush()
    return report


async def recent_alerts(db: AsyncSession, limit: int = 50, *, acknowledged: bool | None = None) -> list[SafetyAlert]:
    stmt = select(SafetyAlert).order_by(SafetyAlert.created_at.desc()).limit(limit)
    if acknowledged is not None:
        stmt = stmt.where(SafetyAlert.acknowledged.is_(acknowledged))
    return list((await db.execute(stmt)).scalars().all())
