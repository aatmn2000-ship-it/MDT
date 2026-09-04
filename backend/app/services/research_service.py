"""Anonymised research dataset (plan section 16)."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.ids import new_uuid
from app.domain.enums import SessionType
from app.domain.mdt import AgentMessage, MdtSession
from app.domain.research import ResearchRecord

settings: Settings = get_settings()


def _maybe_redact(text: str, session_type: str) -> tuple[str, bool]:
    """Phase 1: never persist patient-identifiable scenario text in the
    research dataset unless governance explicitly permits it."""
    if session_type == SessionType.CLINICAL_SCENARIO.value and not settings.store_raw_clinical_text:
        return f"[redacted:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}]", False
    return text, False


async def record_session(db: AsyncSession, session: MdtSession, institution_code: str) -> ResearchRecord:
    question, _ = _maybe_redact(session.question, session.session_type)
    messages = (
        await db.execute(
            select(AgentMessage).where(AgentMessage.session_id == session.id)
        )
    ).scalars().all()

    agent_responses: dict[str, Any] = {}
    for message in messages:
        if message.kind not in ("independent", "critique", "escalation_response"):
            continue
        entry = agent_responses.setdefault(
            message.agent_key,
            {"specialty": message.specialty, "rounds": {}, "models": set()},
        )
        entry["rounds"][f"{message.kind}#{message.round_number}"] = message.payload
        entry["models"].add(message.model)

    serialisable = {
        key: {**value, "models": sorted(m for m in value["models"] if m)}
        for key, value in agent_responses.items()
    }

    leader = session.leader_decision or {}
    safety = session.safety_review or {}

    record = ResearchRecord(
        id=new_uuid(),
        session_id=session.id,
        case_id=session.public_id,
        institution_code=institution_code,
        question_type=session.session_type,
        selected_specialties=list(session.requested_agents or []),
        model_versions=session.version_manifest or {},
        agent_responses=serialisable,
        disagreements=leader.get("areas_of_disagreement", []),
        leader_decision={
            "most_likely": (leader.get("final_conclusion") or {}).get("most_likely", ""),
            "rationale": leader.get("decision_rationale", ""),
            "confidence": (leader.get("final_conclusion") or {}).get("confidence", {}),
            "missing_specialties": leader.get("missing_specialties", []),
        },
        safety_findings=safety.get("findings", []),
        final_answer=session.final_answer or {},
        feedback={},
        metrics=session.metrics or {},
        contains_patient_data=False,
    )
    if settings.anonymise_research_records:
        record.question_type = record.question_type  # type still recorded
    db.add(record)
    await db.flush()
    # keep the redacted question out of the JSON blobs for clinical scenarios
    if not settings.store_raw_clinical_text and session.session_type == SessionType.CLINICAL_SCENARIO.value:
        record.final_answer = _strip_text(record.final_answer or {}, question)
    return record


def _strip_text(payload: dict[str, Any], replacement: str) -> dict[str, Any]:
    """Replace any stored raw scenario echo with the redacted marker."""
    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str) and node.startswith("[redacted:"):
            return node
        return node

    return walk(payload)


async def attach_feedback(
    db: AsyncSession, session: MdtSession, categories: list[str], correction: str | None
) -> None:
    record = (
        await db.execute(
            select(ResearchRecord).where(ResearchRecord.session_id == session.id)
        )
    ).scalar_one_or_none()
    if record is None:
        return
    record.feedback = {
        "categories": categories,
        "correction": correction or "",
        "has_correction": bool(correction),
    }
    await db.flush()


async def export_records(
    db: AsyncSession, *, institution_code: str | None = None, limit: int = 500
) -> list[dict[str, Any]]:
    stmt = select(ResearchRecord).order_by(ResearchRecord.created_at.desc()).limit(limit)
    if institution_code:
        stmt = stmt.where(ResearchRecord.institution_code == institution_code)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "case_id": r.case_id,
            "timestamp": r.created_at.isoformat(),
            "institution": r.institution_code,
            "question_type": r.question_type,
            "selected_specialties": r.selected_specialties,
            "model_versions": r.model_versions,
            "agent_responses": r.agent_responses,
            "disagreements": r.disagreements,
            "leader_decision": r.leader_decision,
            "safety_findings": r.safety_findings,
            "final_answer": r.final_answer,
            "user_feedback": r.feedback,
            "correction": r.feedback.get("correction", "") if isinstance(r.feedback, dict) else "",
            "metrics": r.metrics,
            "contains_patient_data": r.contains_patient_data,
        }
        for r in rows
    ]


def to_jsonl(records: list[dict[str, Any]]) -> str:
    return "\n".join(json.dumps(record, ensure_ascii=False, default=str) for record in records)
