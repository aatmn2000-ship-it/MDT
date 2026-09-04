"""MDT session endpoints — the clinical reasoning pipeline (sections 6-13, 34, 35)."""
from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentPrincipal, DbSession
from app.core.config import Settings, get_settings
from app.core.errors import AuthorizationError, FeatureDisabled, NotFound, ValidationError
from app.core.ids import current_year, format_mdt_id, new_uuid, utcnow
from app.domain.enums import FeedbackCategory, SessionStatus, SessionType
from app.domain.mdt import AgentMessage, Feedback, LeaderDecision, MdtSession, SafetyReview
from app.domain.research import ResearchRecord
from app.services import agent_registry, audit_service, config_service, research_service
from app.services.model_provider import ProviderBundle
from app.services.orchestrator import MdtOrchestrator

settings: Settings = get_settings()
router = APIRouter(prefix="/mdt", tags=["mdt"])


class SessionCreateRequest(BaseModel):
    session_type: str = SessionType.MEDICAL_QUESTION.value
    question: str = Field(min_length=10, max_length=8000)
    clinical_context: str | None = Field(default=None, max_length=20000)
    agent_keys: list[str] = Field(min_length=1, max_length=16)


class FeedbackRequest(BaseModel):
    useful: bool | None = None
    categories: list[str] = Field(default_factory=list)
    correction: str | None = None
    comment: str | None = None


async def next_public_id(db: AsyncSession) -> str:
    year = current_year()
    result = await db.execute(
        select(MdtSession.public_id).where(MdtSession.public_id.like(f"MDT-{year}-%"))
    )
    existing = {row[0] for row in result.all()}
    sequence = 1
    while format_mdt_id(year, sequence) in existing:
        sequence += 1
    return format_mdt_id(year, sequence)


async def _resolve_agents(db: AsyncSession, agent_keys: list[str]) -> list[Any]:
    """Selected specialties must exist and be enabled by the developer (§5)."""
    seen: list[str] = []
    for key in agent_keys:
        if key not in seen:
            seen.append(key)
    agents = []
    unavailable = []
    for key in seen:
        agent = await agent_registry.get_agent(db, key)
        if agent is None:
            unavailable.append({"agent_key": key, "reason": "unknown agent"})
            continue
        availability = agent_registry.availability(agent)
        if not availability["selectable"]:
            unavailable.append({"agent_key": key, "reason": availability["availability_label"]})
            continue
        agents.append(agent)
    if unavailable:
        raise ValidationError(
            "One or more selected specialists are not available.",
            details={"unavailable": unavailable},
        )
    return agents


@router.post("/sessions/preview")
async def preview_selection(
    payload: SessionCreateRequest, db: DbSession, principal: CurrentPrincipal
) -> dict:
    """Validate a selection and show what would run — without model calls."""
    agents = await _resolve_agents(db, payload.agent_keys)
    return {
        "valid": True,
        "agents": [agent_registry.availability(a) for a in agents],
        "rounds": {"round1_independent": len(agents), "round2_critique": len(agents)},
        "escalation_budget": settings.max_escalation_rounds,
        "safety_agent": settings.safety_agent_enabled,
        "provider_configured": settings.model_provider_configured,
    }


@router.post("/sessions")
async def create_session(
    payload: SessionCreateRequest, db: DbSession, principal: CurrentPrincipal, request: Request
) -> dict:
    # 1. Consent gate (section 18)
    from app.services import consent_service

    outstanding = await consent_service.outstanding_policies(db, principal.user.id)
    if outstanding:
        raise AuthorizationError(
            "Consent not completed.",
            details={"outstanding_policies": [p["key"] for p in outstanding]},
        )

    # 2. Feature gate (section 4) — server enforced
    flag = (
        config_service.FEATURE_CLINICAL_SCENARIO
        if payload.session_type == SessionType.CLINICAL_SCENARIO.value
        else config_service.FEATURE_MEDICAL_QUESTION
    )
    if not await config_service.is_enabled(
        db, flag, institution_id=principal.institution.id,
        default=settings.default_feature_medical_question
        if flag == config_service.FEATURE_MEDICAL_QUESTION
        else settings.default_feature_clinical_scenario,
    ):
        raise FeatureDisabled(
            f"'{payload.session_type}' is disabled for your institution.",
            details={"flag": flag},
        )

    # 3. Agent selection (section 5)
    agents = await _resolve_agents(db, payload.agent_keys)
    if len(agents) < settings.min_agents_for_session:
        raise ValidationError(
            f"Select at least {settings.min_agents_for_session} specialists.",
            details={"selected": len(agents)},
        )
    if len(agents) > settings.max_agents_for_session:
        raise ValidationError(
            f"Select at most {settings.max_agents_for_session} specialists.",
            details={"selected": len(agents)},
        )

    # 4. Create the session record
    mdt_session = MdtSession(
        id=new_uuid(),
        public_id=await next_public_id(db),
        institution_id=principal.institution.id,
        user_id=principal.user.id,
        session_type=payload.session_type,
        status=SessionStatus.CREATED.value,
        question=payload.question,
        clinical_context=payload.clinical_context,
        requested_agents=[a.agent_key for a in agents],
        active_agents=[],
        failed_agents=[],
        missing_specialties=[],
        version_manifest={},
    )
    db.add(mdt_session)
    await db.flush()

    # 5. Run the protocol
    orchestrator = MdtOrchestrator(
        db,
        agents,
        provider_bundle=ProviderBundle(settings),
        institution_id=principal.institution.id,
        enable_safety=await config_service.is_enabled(
            db, config_service.FEATURE_SAFETY_AGENT,
            institution_id=principal.institution.id, default=settings.safety_agent_enabled,
        ),
    )
    try:
        mdt_session = await orchestrator.run(mdt_session)
    except Exception:
        mdt_session.status = SessionStatus.FAILED.value
        mdt_session.completed_at = utcnow()
        await db.commit()
        raise

    # 6. Safety alerts + anonymised research record
    await research_service.record_session(db, mdt_session, principal.institution.code)
    safety_payload = mdt_session.safety_review or {}
    for finding in safety_payload.get("findings", []):
        if finding.get("severity") == "critical":
            await audit_service.raise_safety_alert(
                db,
                category=finding.get("category", "other"),
                severity="critical",
                title=f"Critical safety finding in {mdt_session.public_id}",
                detail=finding.get("description", "")[:1000],
                session_id=mdt_session.id,
                institution_id=mdt_session.institution_id,
            )
    if mdt_session.status == SessionStatus.BLOCKED.value:
        await audit_service.raise_safety_alert(
            db,
            category="blocked_response",
            severity="critical",
            title=f"Response blocked in {mdt_session.public_id}",
            detail=mdt_session.blocked_reason or "",
            session_id=mdt_session.id,
            institution_id=mdt_session.institution_id,
        )
    for flag in (safety_payload.get("suspected_fabrications") or [])[:3]:
        await audit_service.raise_safety_alert(
            db,
            category="hallucination_suspected",
            severity="review",
            title=f"Suspected unsupported citation in {mdt_session.public_id}",
            detail=flag[:500],
            session_id=mdt_session.id,
            institution_id=mdt_session.institution_id,
        )

    await audit_service.record(
        db,
        action="mdt.session_completed",
        actor_user_id=principal.user.id,
        actor_email=principal.user.email,
        institution_id=principal.institution.id,
        resource_type="mdt_session",
        resource_id=mdt_session.public_id,
        severity="review" if mdt_session.status != SessionStatus.COMPLETED.value else "info",
        request=request,
        metadata={
            "status": mdt_session.status,
            "agents": mdt_session.requested_agents,
            "escalations": mdt_session.escalations_used,
            "safety_outcome": mdt_session.safety_outcome,
        },
    )
    await db.commit()
    return {
        "session_id": mdt_session.id,
        "public_id": mdt_session.public_id,
        "status": mdt_session.status,
        "final_answer": mdt_session.final_answer,
        "metrics": mdt_session.metrics,
    }


@router.get("/sessions")
async def list_sessions(db: DbSession, principal: CurrentPrincipal, limit: int = 20) -> dict:
    stmt = (
        select(MdtSession)
        .where(MdtSession.user_id == principal.user.id)
        .order_by(desc(MdtSession.started_at))
        .limit(min(limit, 100))
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "sessions": [
            {
                "public_id": s.public_id,
                "session_type": s.session_type,
                "status": s.status,
                "question_preview": s.question[:160],
                "agents": s.requested_agents,
                "safety_outcome": s.safety_outcome,
                "started_at": s.started_at.isoformat(),
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            }
            for s in rows
        ]
    }


@router.get("/sessions/{public_id}")
async def get_session(public_id: str, db: DbSession, principal: CurrentPrincipal) -> dict:
    result = await db.execute(select(MdtSession).where(MdtSession.public_id == public_id))
    session = result.scalar_one_or_none()
    if session is None:
        raise NotFound("Session not found.")
    if session.user_id != principal.user.id and not principal.has_role(
        "developer", "institution_admin", "super_admin"
    ):
        raise AuthorizationError("Not your session.")

    messages = (
        await db.execute(
            select(AgentMessage)
            .where(AgentMessage.session_id == session.id)
            .order_by(AgentMessage.round_number, AgentMessage.agent_key)
        )
    ).scalars().all()
    leader_rows = (
        await db.execute(
            select(LeaderDecision)
            .where(LeaderDecision.session_id == session.id)
            .order_by(LeaderDecision.created_at)
        )
    ).scalars().all()
    safety_rows = (
        await db.execute(
            select(SafetyReview)
            .where(SafetyReview.session_id == session.id)
            .order_by(SafetyReview.created_at)
        )
    ).scalars().all()

    return {
        "public_id": session.public_id,
        "session_type": session.session_type,
        "status": session.status,
        "question": session.question,
        "clinical_context": session.clinical_context,
        "requested_agents": session.requested_agents,
        "failed_agents": session.failed_agents,
        "warnings": session.warnings,
        "rounds_completed": session.rounds_completed,
        "escalations_used": session.escalations_used,
        "versions": session.version_manifest,
        "transcript": [
            {
                "round": m.round_number,
                "kind": m.kind,
                "agent_key": m.agent_key,
                "specialty": m.specialty,
                "status": m.status,
                "error": m.error_message,
                "model": m.model,
                "prompt_version": m.prompt_version,
                "latency_ms": m.latency_ms,
                "payload": m.payload,
            }
            for m in messages
        ],
        "leader_decisions": [
            {
                "round": d.round_number,
                "payload": d.payload,
                "escalations": d.escalations,
                "rationale": d.rationale,
                "model": d.model,
            }
            for d in leader_rows
        ],
        "safety_reviews": [
            {
                "round": s.round_number,
                "outcome": s.outcome,
                "blocked": s.blocked,
                "counts": s.counts,
                "payload": s.payload,
                "model": s.model,
            }
            for s in safety_rows
        ],
        "uncertainty": session.uncertainty,
        "leader_decision": session.leader_decision,
        "final_answer": session.final_answer,
        "metrics": session.metrics,
        "started_at": session.started_at.isoformat(),
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
    }


@router.post("/sessions/{public_id}/feedback")
async def add_feedback(
    public_id: str, payload: FeedbackRequest, db: DbSession, principal: CurrentPrincipal
) -> dict:
    result = await db.execute(select(MdtSession).where(MdtSession.public_id == public_id))
    session = result.scalar_one_or_none()
    if session is None:
        raise NotFound("Session not found.")

    known = {c.value for c in FeedbackCategory}
    categories = [c for c in payload.categories if c in known]

    feedback = Feedback(
        id=new_uuid(),
        session_id=session.id,
        user_id=principal.user.id,
        useful=payload.useful,
        categories=categories,
        correction=payload.correction,
        comment=payload.comment,
    )
    db.add(feedback)

    if "unsafe" in categories or (payload.useful is False and "unsafe" in categories):
        await audit_service.raise_safety_alert(
            db,
            category="user_reported_unsafe",
            severity="critical",
            title=f"User reported unsafe output for {public_id}",
            detail=payload.comment or payload.correction or "",
            session_id=session.id,
            institution_id=session.institution_id,
        )
    if categories:
        await research_service.attach_feedback(db, session, categories, payload.correction or payload.comment)
    await audit_service.record(
        db, action="mdt.feedback", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=principal.institution.id,
        resource_type="mdt_session", resource_id=public_id,
        metadata={"useful": payload.useful, "categories": categories},
    )
    await db.commit()
    return {"recorded": True, "categories": categories}


@router.get("/sessions/{public_id}/research-record")
async def get_research_record(public_id: str, db: DbSession, principal: CurrentPrincipal) -> dict:
    """Exportable anonymised research record (section 16)."""
    result = await db.execute(select(MdtSession).where(MdtSession.public_id == public_id))
    session = result.scalar_one_or_none()
    if session is None:
        raise NotFound("Session not found.")
    if not principal.has_role("developer", "institution_admin", "super_admin", "reviewer"):
        raise AuthorizationError("Research export requires a reviewer or developer role.")
    record = (
        await db.execute(
            select(ResearchRecord).where(ResearchRecord.session_id == session.id)
        )
    ).scalar_one_or_none()
    if record is None:
        raise NotFound("No research record for this session.")
    return {
        "case_id": record.case_id,
        "question_type": record.question_type,
        "institution_code": record.institution_code,
        "selected_specialties": record.selected_specialties,
        "model_versions": record.model_versions,
        "disagreements": record.disagreements,
        "leader_decision": record.leader_decision,
        "safety_findings": record.safety_findings,
        "final_answer": record.final_answer,
        "feedback": record.feedback,
        "metrics": record.metrics,
        "contains_patient_data": record.contains_patient_data,
        "question_fingerprint": hashlib.sha256(session.question.encode("utf-8")).hexdigest()[:16],
    }
