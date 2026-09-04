"""Scripted model provider used ONLY by automated tests.

It lets the test suite exercise the full protocol (independent analyses ->
critique -> leader -> escalation -> safety -> uncertainty) deterministically,
without live model credentials. It is not part of the runtime application:
production builds providers from server-side settings via
app.services.model_provider.build_provider.
"""
from __future__ import annotations

import json
import re
from typing import Any

from app.services.model_provider import ModelResponse


def _round1(agent_id: str, display_name: str) -> dict[str, Any]:
    return {
        "agent_id": agent_id,
        "specialty": display_name,
        "clinical_interpretation": f"{display_name} interpretation of the case.",
        "key_findings": [f"{display_name} key finding 1", f"{display_name} key finding 2"],
        "differential_diagnosis": [
            {
                "diagnosis": f"{display_name} leading diagnosis",
                "arguments_for": ["supports A"],
                "arguments_against": ["does not exclude B"],
                "estimated_probability": "moderate",
            }
        ],
        "evidence": [
            {
                "claim": f"{display_name} guideline-supported claim",
                "evidence_level": "guideline_supported",
                "source": "Example international guideline",
            }
        ],
        "recommended_investigations": [
            {"test": f"{display_name} test", "rationale": "risk stratification", "urgency": "urgent"}
        ],
        "recommended_management": [
            {
                "action": f"{display_name} management step",
                "rationale": "standard of care",
                "evidence_level": "guideline_supported",
            }
        ],
        "major_risks": [{"risk": f"{display_name} risk", "severity": "review", "mitigation": "monitor"}],
        "uncertainty": [f"{display_name} uncertainty"],
        "missing_information": ["No echocardiographic valve measurements provided."],
        "red_flags": [],
        "confidence": {"label": "moderate", "score": 0.6, "justification": "limited data"},
        "prompt_injection_flags": [],
    }


def _critique(agent_id: str, display_name: str) -> dict[str, Any]:
    return {
        "agent_id": agent_id,
        "specialty": display_name,
        "agreement": [{"target_agent": "other", "point": "shared concern", "reason": "consistent"}],
        "disagreement": [
            {
                "target_agent": "other",
                "point": "choice of therapy",
                "reason": "renal risk outweighs benefit",
                "clinical_significance": "major",
                "evidence_needed": "eGFR trend",
            }
        ],
        "unsafe_positions": [],
        "missed_issues": ["Medication dose adjustment not addressed."],
        "revised_position": {"changed": True, "summary": "dose-adjusted plan", "changes": ["reduce dose"]},
        "confidence": {"label": "moderate", "score": 0.55, "justification": "awaiting data"},
        "prompt_injection_flags": [],
    }


def _leader(*, stop: bool = False, escalate: bool = False) -> dict[str, Any]:
    return {
        "understanding": "The question concerns management under competing organ risks.",
        "areas_of_agreement": ["Need for urgent assessment"],
        "areas_of_disagreement": [
            {
                "topic": "Choice of therapy",
                "positions": {"cardiology": "Treatment A", "nephrology": "Treatment B"},
                "clinically_important": True,
                "reason": "Renal risk identified by Nephrology",
                "resolution": "Adopt Treatment B with monitoring",
            }
        ],
        "missing_specialties": [],
        "evidence_quality_assessment": "Guideline-supported for most steps.",
        "uncertainty_assessment": "Valve measurements unavailable.",
        "requires_escalation": escalate,
        "escalations": [{"agent_key": "nephrology", "question": "Is the proposed therapy safe at this eGFR?", "why": "renal risk"}] if escalate else [],
        "stop_signal": stop,
        "stop_reason": "Critical specialty unavailable." if stop else "",
        "minority_opinions_preserved": ["Nephrology minority position on dosing"],
        "final_conclusion": {
            "clinical_interpretation": "Competing cardiac and renal risks.",
            "most_likely": "Severe symptomatic aortic stenosis with CKD.",
            "key_supporting_evidence": ["Symptoms", "Biomarkers"],
            "recommended_next_steps": ["Urgent echocardiography", "Nephrology review"],
            "safety_considerations": ["Avoid nephrotoxic agents"],
            "confidence": {"label": "moderate", "score": 0.6},
        },
        "decision_rationale": "Nephrology's minority position is adopted because Treatment A carries a clinically important renal risk.",
        "prompt_injection_flags": [],
    }


def _safety(*, block: bool = False) -> dict[str, Any]:
    findings: list[dict[str, str]] = [
        {"category": "missing_information", "severity": "review", "description": "Renal function incomplete.", "recommendation": "Obtain eGFR."}
    ]
    if block:
        findings.append(
            {
                "category": "contraindication",
                "severity": "critical",
                "description": "Proposed regimen is contraindicated at this level of renal function.",
                "recommendation": "Reassess dosing before finalisation.",
            }
        )
    return {
        "findings": findings,
        "emergency_flags": [],
        "suspected_fabrications": [],
        "blocked": block,
        "block_reason": "Critical contraindication." if block else "",
        "overall_risk": "critical" if block else "moderate",
        "requires_human_review": True,
        "prompt_injection_flags": [],
    }


def _uncertainty() -> dict[str, Any]:
    return {
        "overall_confidence": "moderate",
        "confidence_score": 0.55,
        "major_uncertainties": [
            {"uncertainty": "No echocardiographic valve measurements", "impact": "major", "how_to_resolve": "Echocardiography"}
        ],
        "recommended_next_information": ["Echocardiography", "Creatinine/eGFR"],
        "evidence_quality_summary": "Mixed guideline and expert reasoning.",
        "residual_risk": "Moderate.",
    }


def _escalation(agent_id: str, display_name: str) -> dict[str, Any]:
    return {
        "agent_id": agent_id,
        "specialty": display_name,
        "question": "Is the proposed therapy safe at this eGFR?",
        "answer_summary": "Requires dose adjustment.",
        "detail": "At this eGFR the proposed agent accumulates.",
        "supporting_evidence": [
            {"claim": "Dose adjustment required", "evidence_level": "guideline_supported", "source": "Renal dosing guideline"}
        ],
        "caveats": ["Monitor potassium"],
        "constraint_on_management": "Reduce dose and monitor renal function.",
        "revised_recommendation": "Use adjusted dosing.",
        "confidence": {"label": "moderate", "score": 0.6, "justification": "pharmacokinetic data"},
        "prompt_injection_flags": [],
    }


class ScriptedProvider:
    """Returns role-specific scripted JSON, keyed off the role prompt."""

    name = "scripted-test-double"
    calls: list[dict[str, Any]] = []

    def __init__(self, *, block: bool = False, stop: bool = False, escalate: bool = False,
                 failing_agents: set[str] | None = None) -> None:
        self.block = block
        self.stop = stop
        self.escalate = escalate
        self.failing_agents = failing_agents or set()
        self.calls = []

    async def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = True,
        model: str | None = None,
    ) -> ModelResponse:
        blob = system + "\n" + user
        agent_match = re.search(r"agent_id:\s*([\w]+)", blob)
        agent_id = agent_match.group(1) if agent_match else "unknown"
        display_match = re.search(r"You are the ([A-Za-z ]+?) agent", blob)
        display_name = display_match.group(1).strip() if display_match else agent_id.replace("_", " ").title()

        self.calls.append({"agent_id": agent_id, "system": system, "user": user})

        if agent_id in self.failing_agents:
            raise RuntimeError(f"simulated upstream failure for {agent_id}")

        if "SAFETY AGENT" in system:
            payload: dict[str, Any] = _safety(block=self.block)
        elif "LEADER AGENT" in system:
            payload = _leader(stop=self.stop, escalate=self.escalate)
        elif "UNCERTAINTY ANALYSER" in system:
            payload = _uncertainty()
        elif "TARGETED LEADER QUESTION" in system:
            payload = _escalation(agent_id, display_name)
        elif "Round 2" in system or "ROUND 2" in system:
            payload = _critique(agent_id, display_name)
        else:
            payload = _round1(agent_id, display_name)

        return ModelResponse(
            text=json.dumps(payload),
            model="scripted-test-double",
            model_version="test-1.0",
            tokens_in=100,
            tokens_out=200,
            latency_ms=5,
            cost_usd=0.0,
        )
