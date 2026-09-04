"""Domain enums shared by ORM models, schemas and the orchestrator."""
from __future__ import annotations

from enum import StrEnum


class SessionType(StrEnum):
    MEDICAL_QUESTION = "medical_question"
    CLINICAL_SCENARIO = "clinical_scenario"


class SessionStatus(StrEnum):
    CREATED = "created"
    ROUND1_INDEPENDENT = "round1_independent"
    ROUND2_CRITIQUE = "round2_critique"
    ESCALATION = "escalation"
    LEADER_ADJUDICATION = "leader_adjudication"
    SAFETY_REVIEW = "safety_review"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    STOPPED = "stopped"          # leader escalated to human (section 43)


class AgentStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    DEGRADED = "degraded"
    EXPERIMENTAL = "experimental"


class AgentCallStatus(StrEnum):
    OK = "ok"
    ERROR = "error"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"
    INVALID_OUTPUT = "invalid_output"


class RoundKind(StrEnum):
    INDEPENDENT = "independent"          # Round 1
    CRITIQUE = "critique"                # Round 2
    ESCALATION_RESPONSE = "escalation_response"
    LEADER = "leader"
    SAFETY = "safety"


class Severity(StrEnum):
    INFO = "info"
    REVIEW = "review"
    CRITICAL = "critical"


class SafetyOutcome(StrEnum):
    PASSED = "passed"
    REVIEW_REQUIRED = "review_required"
    BLOCKED = "blocked"


class EvidenceLevel(StrEnum):
    GUIDELINE_SUPPORTED = "guideline_supported"
    EVIDENCE_SUPPORTED = "evidence_supported"
    EXPERT_REASONING = "expert_reasoning"
    INFERENCE = "inference"
    UNCERTAIN = "uncertain"


class Architecture(StrEnum):
    """Architectures compared by the evaluation harness (plan section 37)."""

    SINGLE = "single_agent"
    MULTI_INDEPENDENT = "multi_independent"
    SPECIALISTS_PLUS_LEADER = "specialists_leader"
    SPECIALISTS_LEADER_SAFETY = "specialists_leader_safety"


class UserStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DISABLED = "disabled"
    PENDING = "pending"


class SystemState(StrEnum):
    ACTIVE = "active"
    DEGRADED = "degraded"
    DISABLED = "disabled"


class FeedbackCategory(StrEnum):
    INCORRECT = "incorrect"
    INCOMPLETE = "incomplete"
    UNSAFE = "unsafe"
    POOR_REASONING = "poor_reasoning"
    WRONG_SPECIALTY_EMPHASIS = "wrong_specialty_emphasis"
    CITATION_PROBLEM = "citation_problem"
    OTHER = "other"


class ConfidenceLabel(StrEnum):
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"
    VERY_LOW = "very_low"
