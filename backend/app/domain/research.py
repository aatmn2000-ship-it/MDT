"""Research, evaluation and analytics models (sections 15, 16, 29, 36, 37)."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.db import Base
from app.core.ids import new_uuid


class EvaluationCase(Base):
    """A benchmark case: question + expert reference + metadata."""

    __tablename__ = "evaluation_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(128), default="general", nullable=False)
    specialties: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    reference_answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reference_points: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    critical_safety_points: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class EvaluationRun(Base):
    """One architecture-comparison experiment (section 37)."""

    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    architectures: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    case_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    aggregate_metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("evaluation_runs.id"), index=True, nullable=False)
    case_id: Mapped[str] = mapped_column(String(36), nullable=False)
    architecture: Mapped[str] = mapped_column(String(64), nullable=False)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    scores: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    output: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class ArenaComparison(Base):
    """Internal pairwise comparison (the 'arena' pattern) between two outputs."""

    __tablename__ = "arena_comparisons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    case_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    variant_a: Mapped[str] = mapped_column(String(64), nullable=False)
    variant_b: Mapped[str] = mapped_column(String(64), nullable=False)
    winner: Mapped[str | None] = mapped_column(String(16), nullable=True)  # a|b|tie
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reviewer: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    anonymised: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class LmarenaExport(Base):
    """Record-only outbound adapter (section 15). Never in the clinical path."""

    __tablename__ = "lmarena_exports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(64), default="session_benchmark", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    endpoint: Mapped[str | None] = mapped_column(String(512), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    response: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    contains_patient_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class DailyReport(Base):
    __tablename__ = "daily_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    institution_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    rendered: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class ResearchRecord(Base):
    """Anonymised, exportable research record (section 16)."""

    __tablename__ = "research_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    institution_code: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    question_type: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    selected_specialties: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    model_versions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    agent_responses: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    disagreements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    leader_decision: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    safety_findings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    final_answer: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    feedback: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    contains_patient_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
