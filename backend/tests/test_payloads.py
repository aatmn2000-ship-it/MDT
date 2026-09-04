from app.services.payloads import (
    normalize_critique,
    normalize_leader,
    normalize_round1,
    normalize_safety,
    summarise_round1,
)


def test_round1_is_coerced_into_schema():
    payload = normalize_round1("cardiology", "Cardiology", {"clinical_interpretation": "x"})
    assert payload["agent_id"] == "cardiology"
    assert payload["specialty"] == "Cardiology"
    assert payload["differential_diagnosis"] == []
    assert payload["confidence"]["label"] in {"high", "moderate", "low", "very_low"}


def test_percentage_confidence_is_clamped():
    payload = normalize_round1("a", "A", {"confidence": {"label": "high", "score": 85}})
    assert payload["confidence"]["score"] == 0.85


def test_unknown_evidence_level_falls_back_to_uncertain():
    payload = normalize_round1("a", "A", {"evidence": [{"claim": "c", "evidence_level": "RCT-level"}]})
    assert payload["evidence"][0]["evidence_level"] == "uncertain"


def test_critique_preserves_disagreement():
    raw = {
        "disagreement": [
            {"target_agent": "nephrology", "point": "dose", "reason": "renal risk",
             "clinical_significance": "major", "evidence_needed": "eGFR"}
        ]
    }
    payload = normalize_critique("cardiology", "Cardiology", raw)
    assert payload["disagreement"][0]["clinical_significance"] == "major"


def test_leader_schema_defaults():
    payload = normalize_leader({})
    assert payload["requires_escalation"] is False
    assert payload["final_conclusion"]["confidence"]["score"] == 0.5


def test_safety_blocking_derives_from_critical_findings():
    payload = normalize_safety({"findings": [{"severity": "critical", "description": "danger"}]})
    assert payload["blocked"] is True
    assert payload["counts"]["critical"] == 1


def test_summary_view_truncates_lists():
    payload = normalize_round1("a", "A", {"key_findings": [f"f{i}" for i in range(20)]})
    assert len(summarise_round1(payload)["key_findings"]) == 6
