"""MDT session, agent messages, leader decisions, safety review, feedback.

The stored payloads are the reproducibility audit trail (plan section 34).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.db import Base
from app.core.ids import new_uuid


class MdtSession(Base):
    __tablename__ = "mdt_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    institution_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    session_type: Mapped[str] = mapped_column(String(32), default="medical_question", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="created", nullable=False)

    question: Mapped[str] = mapped_column(Text, nullable=False)
    clinical_context: Mapped[str | None] = mapped_column(Text, nullable=True)

    requested_agents: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    active_agents: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    failed_agents: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    missing_specialties: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    rounds_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    escalations_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    version_manifest: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    leader_decision: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    safety_review: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    uncertainty: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    final_answer: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    safety_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    blocked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    tokens_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    evaluation_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)

    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AgentMessage(Base):
    __tablename__ = "agent_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mdt_sessions.id"), nullable=False, index=True
    )
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    specialty: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), default="independent", nullable=False)

    status: Mapped[str] = mapped_column(String(32), default="ok", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    agent_version: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), default="", nullable=False)

    tokens_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    prompt_injection_flags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class LeaderDecision(Base):
    __tablename__ = "leader_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mdt_sessions.id"), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    escalations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    missing_specialties: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    requires_escalation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stop_signal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class SafetyReview(Base):
    __tablename__ = "safety_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mdt_sessions.id"), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), default="passed", nullable=False)
    blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    counts: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    emergency_flags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    model: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mdt_sessions.id"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    useful: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    categories: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    correction: Mapped[str | None] = mapped_column(Text, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
