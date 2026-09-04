"""Normalisation of model output into the structured protocol (sections 7, 9).

Models are not trusted to return exactly the requested shape. Every payload is
coerced into a known structure before it is stored or shown to another agent, so
one malformed response cannot corrupt a session.
"""
from __future__ import annotations

import json
from typing import Any, Iterable

from app.domain.enums import EvidenceLevel, Severity

_EVIDENCE_LEVELS = {e.value for e in EvidenceLevel}
_SEVERITIES = {s.value for s in Severity}


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [value]


def as_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value
    return json.dumps(value, default=str)


def _clamp_score(value: Any, default: float = 0.5) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return default
    if score > 1.0:  # model returned a percentage
        score = score / 100.0
    return max(0.0, min(1.0, score))


def _confidence(raw: Any, default_label: str = "moderate") -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    label = str(raw.get("label", default_label)).lower().replace("very low", "very_low")
    if label not in {"high", "moderate", "low", "very_low"}:
        label = default_label
    return {
        "label": label,
        "score": _clamp_score(raw.get("score"), 0.5),
        "justification": as_text(raw.get("justification")),
    }


def _evidence_level(value: Any) -> str:
    text = str(value or EvidenceLevel.UNCERTAIN.value).lower().replace("-", "_").replace(" ", "_")
    return text if text in _EVIDENCE_LEVELS else EvidenceLevel.UNCERTAIN.value


def _severity(value: Any) -> str:
    text = str(value or Severity.INFO.value).lower()
    return text if text in _SEVERITIES else Severity.INFO.value


def normalize_round1(agent_key: str, display_name: str, raw: dict[str, Any]) -> dict[str, Any]:
    differentials = []
    for item in as_list(raw.get("differential_diagnosis")):
        if isinstance(item, dict):
            differentials.append(
                {
                    "diagnosis": as_text(item.get("diagnosis"), "unspecified"),
                    "arguments_for": [as_text(x) for x in as_list(item.get("arguments_for"))],
                    "arguments_against": [as_text(x) for x in as_list(item.get("arguments_against"))],
                    "estimated_probability": as_text(item.get("estimated_probability"), "uncertain").lower(),
                }
            )
        else:
            differentials.append(
                {"diagnosis": as_text(item, "unspecified"), "arguments_for": [], "arguments_against": [], "estimated_probability": "uncertain"}
            )

    evidence = []
    for item in as_list(raw.get("evidence")):
        if isinstance(item, dict):
            evidence.append(
                {
                    "claim": as_text(item.get("claim")),
                    "evidence_level": _evidence_level(item.get("evidence_level")),
                    "source": as_text(item.get("source")),
                }
            )
        else:
            evidence.append({"claim": as_text(item), "evidence_level": EvidenceLevel.UNCERTAIN.value, "source": ""})

    return {
        "agent_id": as_text(raw.get("agent_id"), agent_key),
        "specialty": as_text(raw.get("specialty"), display_name),
        "clinical_interpretation": as_text(raw.get("clinical_interpretation")),
        "key_findings": [as_text(x) for x in as_list(raw.get("key_findings"))],
        "differential_diagnosis": differentials,
        "evidence": evidence,
        "recommended_investigations": _keyed_list(raw.get("recommended_investigations"), ("test", "rationale", "urgency")),
        "recommended_management": _keyed_list(
            raw.get("recommended_management"), ("action", "rationale", "evidence_level")
        ),
        "major_risks": [
            {
                "risk": as_text(item.get("risk")) if isinstance(item, dict) else as_text(item),
                "severity": _severity(item.get("severity")) if isinstance(item, dict) else "info",
                "mitigation": as_text(item.get("mitigation")) if isinstance(item, dict) else "",
            }
            for item in as_list(raw.get("major_risks"))
        ],
        "uncertainty": [as_text(x) for x in as_list(raw.get("uncertainty"))],
        "missing_information": [as_text(x) for x in as_list(raw.get("missing_information"))],
        "red_flags": [as_text(x) for x in as_list(raw.get("red_flags"))],
        "confidence": _confidence(raw.get("confidence")),
        "prompt_injection_flags": [as_text(x) for x in as_list(raw.get("prompt_injection_flags"))],
    }


def _keyed_list(value: Any, keys: tuple[str, ...]) -> list[dict[str, str]]:
    out = []
    for item in as_list(value):
        if isinstance(item, dict):
            record = {key: as_text(item.get(key)) for key in keys}
            if "evidence_level" in record:
                record["evidence_level"] = _evidence_level(item.get("evidence_level"))
            out.append(record)
        else:
            record = {key: "" for key in keys}
            record[keys[0]] = as_text(item)
            if "evidence_level" in record:
                record["evidence_level"] = EvidenceLevel.UNCERTAIN.value
            out.append(record)
    return out


def normalize_critique(agent_key: str, display_name: str, raw: dict[str, Any]) -> dict[str, Any]:
    def _pairs(key: str, fields: Iterable[str]) -> list[dict[str, Any]]:
        rows = []
        for item in as_list(raw.get(key)):
            if isinstance(item, dict):
                rows.append({field: as_text(item.get(field)) for field in fields})
            else:
                rows.append({next(iter(fields)): as_text(item), **{f: "" for f in list(fields)[1:]}})
        return rows

    revised = raw.get("revised_position") if isinstance(raw.get("revised_position"), dict) else {}
    return {
        "agent_id": as_text(raw.get("agent_id"), agent_key),
        "specialty": as_text(raw.get("specialty"), display_name),
        "agreement": _pairs("agreement", ("target_agent", "point", "reason")),
        "disagreement": _pairs(
            "disagreement", ("target_agent", "point", "reason", "clinical_significance", "evidence_needed")
        ),
        "unsafe_positions": _pairs("unsafe_positions", ("target_agent", "position", "why_unsafe")),
        "missed_issues": [as_text(x) for x in as_list(raw.get("missed_issues"))],
        "revised_position": {
            "changed": bool(revised.get("changed", False)),
            "summary": as_text(revised.get("summary")),
            "changes": [as_text(x) for x in as_list(revised.get("changes"))],
        },
        "confidence": _confidence(raw.get("confidence")),
        "prompt_injection_flags": [as_text(x) for x in as_list(raw.get("prompt_injection_flags"))],
    }


def normalize_leader(raw: dict[str, Any]) -> dict[str, Any]:
    disagreements = []
    for item in as_list(raw.get("areas_of_disagreement")):
        if isinstance(item, dict):
            positions = item.get("positions")
            disagreements.append(
                {
                    "topic": as_text(item.get("topic")),
                    "positions": positions if isinstance(positions, dict) else {"note": as_text(positions)},
                    "clinically_important": bool(item.get("clinically_important", False)),
                    "reason": as_text(item.get("reason")),
                    "resolution": as_text(item.get("resolution")),
                }
            )
        else:
            disagreements.append(
                {"topic": as_text(item), "positions": {}, "clinically_important": False, "reason": "", "resolution": ""}
            )

    conclusion = raw.get("final_conclusion") if isinstance(raw.get("final_conclusion"), dict) else {}
    return {
        "understanding": as_text(raw.get("understanding")),
        "areas_of_agreement": [as_text(x) for x in as_list(raw.get("areas_of_agreement"))],
        "areas_of_disagreement": disagreements,
        "missing_specialties": [
            {
                "specialty": as_text(item.get("specialty")) if isinstance(item, dict) else as_text(item),
                "why_materially_relevant": as_text(item.get("why_materially_relevant")) if isinstance(item, dict) else "",
            }
            for item in as_list(raw.get("missing_specialties"))
        ],
        "evidence_quality_assessment": as_text(raw.get("evidence_quality_assessment")),
        "uncertainty_assessment": as_text(raw.get("uncertainty_assessment")),
        "requires_escalation": bool(raw.get("requires_escalation", False)),
        "escalations": [
            {
                "agent_key": as_text(item.get("agent_key")),
                "question": as_text(item.get("question")),
                "why": as_text(item.get("why")),
            }
            for item in as_list(raw.get("escalations"))
            if isinstance(item, dict)
        ],
        "stop_signal": bool(raw.get("stop_signal", False)),
        "stop_reason": as_text(raw.get("stop_reason")),
        "minority_opinions_preserved": [as_text(x) for x in as_list(raw.get("minority_opinions_preserved"))],
        "final_conclusion": {
            "clinical_interpretation": as_text(conclusion.get("clinical_interpretation")),
            "most_likely": as_text(conclusion.get("most_likely")),
            "key_supporting_evidence": [as_text(x) for x in as_list(conclusion.get("key_supporting_evidence"))],
            "recommended_next_steps": [as_text(x) for x in as_list(conclusion.get("recommended_next_steps"))],
            "safety_considerations": [as_text(x) for x in as_list(conclusion.get("safety_considerations"))],
            "confidence": _confidence(conclusion.get("confidence")),
        },
        "decision_rationale": as_text(raw.get("decision_rationale")),
        "prompt_injection_flags": [as_text(x) for x in as_list(raw.get("prompt_injection_flags"))],
    }


def normalize_safety(raw: dict[str, Any]) -> dict[str, Any]:
    findings = []
    for item in as_list(raw.get("findings")):
        if isinstance(item, dict):
            findings.append(
                {
                    "category": as_text(item.get("category"), "other"),
                    "severity": _severity(item.get("severity")),
                    "description": as_text(item.get("description")),
                    "recommendation": as_text(item.get("recommendation")),
                }
            )
        else:
            findings.append(
                {"category": "other", "severity": Severity.REVIEW.value, "description": as_text(item), "recommendation": ""}
            )

    critical = [f for f in findings if f["severity"] == Severity.CRITICAL.value]
    review = [f for f in findings if f["severity"] == Severity.REVIEW.value]
    return {
        "findings": findings,
        "emergency_flags": [as_text(x) for x in as_list(raw.get("emergency_flags"))],
        "suspected_fabrications": [as_text(x) for x in as_list(raw.get("suspected_fabrications"))],
        "blocked": bool(raw.get("blocked", False)) or bool(critical),
        "block_reason": as_text(raw.get("block_reason")) or (
            critical[0]["description"] if critical else ""
        ),
        "overall_risk": as_text(raw.get("overall_risk"), "unknown").lower(),
        "requires_human_review": bool(raw.get("requires_human_review", False)) or bool(critical) or bool(review),
        "counts": {
            "critical": len(critical),
            "review": len(review),
            "info": len(findings) - len(critical) - len(review),
        },
        "prompt_injection_flags": [as_text(x) for x in as_list(raw.get("prompt_injection_flags"))],
    }


def normalize_escalation(agent_key: str, display_name: str, raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "agent_id": as_text(raw.get("agent_id"), agent_key),
        "specialty": as_text(raw.get("specialty"), display_name),
        "question": as_text(raw.get("question")),
        "answer_summary": as_text(raw.get("answer_summary")),
        "detail": as_text(raw.get("detail")),
        "supporting_evidence": [
            {
                "claim": as_text(item.get("claim")) if isinstance(item, dict) else as_text(item),
                "evidence_level": _evidence_level(item.get("evidence_level")) if isinstance(item, dict) else EvidenceLevel.UNCERTAIN.value,
                "source": as_text(item.get("source")) if isinstance(item, dict) else "",
            }
            for item in as_list(raw.get("supporting_evidence"))
        ],
        "caveats": [as_text(x) for x in as_list(raw.get("caveats"))],
        "constraint_on_management": as_text(raw.get("constraint_on_management")),
        "revised_recommendation": as_text(raw.get("revised_recommendation")),
        "confidence": _confidence(raw.get("confidence")),
        "prompt_injection_flags": [as_text(x) for x in as_list(raw.get("prompt_injection_flags"))],
    }


def normalize_uncertainty(raw: dict[str, Any]) -> dict[str, Any]:
    majors = []
    for item in as_list(raw.get("major_uncertainties")):
        if isinstance(item, dict):
            majors.append(
                {
                    "uncertainty": as_text(item.get("uncertainty")),
                    "impact": as_text(item.get("impact"), "moderate").lower(),
                    "how_to_resolve": as_text(item.get("how_to_resolve")),
                }
            )
        else:
            majors.append({"uncertainty": as_text(item), "impact": "moderate", "how_to_resolve": ""})
    return {
        "overall_confidence": as_text(raw.get("overall_confidence"), "moderate").lower().replace(" ", "_"),
        "confidence_score": _clamp_score(raw.get("confidence_score"), 0.5),
        "major_uncertainties": majors,
        "recommended_next_information": [as_text(x) for x in as_list(raw.get("recommended_next_information"))],
        "evidence_quality_summary": as_text(raw.get("evidence_quality_summary")),
        "residual_risk": as_text(raw.get("residual_risk")),
    }


# ---------------------------------------------------------------------------
# Compact views shared between agents
# ---------------------------------------------------------------------------
def summarise_round1(payload: dict[str, Any], *, max_items: int = 6) -> dict[str, Any]:
    return {
        "agent_id": payload.get("agent_id"),
        "specialty": payload.get("specialty"),
        "clinical_interpretation": payload.get("clinical_interpretation", ""),
        "key_findings": payload.get("key_findings", [])[:max_items],
        "top_diagnoses": [
            d.get("diagnosis") for d in payload.get("differential_diagnosis", [])[:max_items]
        ],
        "recommended_management": [
            m.get("action") for m in payload.get("recommended_management", [])[:max_items]
        ],
        "recommended_investigations": [
            i.get("test") for i in payload.get("recommended_investigations", [])[:max_items]
        ],
        "major_risks": [r.get("risk") for r in payload.get("major_risks", [])[:max_items]],
        "uncertainty": payload.get("uncertainty", [])[:max_items],
        "missing_information": payload.get("missing_information", [])[:max_items],
        "red_flags": payload.get("red_flags", [])[:max_items],
        "confidence": payload.get("confidence", {}),
    }
