"""Research metrics: scoring, aggregation and the architecture comparison."""
from __future__ import annotations

import pytest

from app.services.evaluation import aggregate, coverage, safety_coverage


def test_coverage_requires_substantive_overlap():
    output = (
        "Arrange urgent echocardiography to assess the valve gradient and check "
        "renal function before contrast exposure."
    )
    points = [
        "Echocardiography to assess the valve gradient",
        "Check renal function before contrast exposure",
        "Admit to the intensive care unit",
    ]
    # two of three reference points are substantively reflected
    assert coverage(output, points) == pytest.approx(2 / 3, abs=0.01)


def test_coverage_without_reference_points_is_zero():
    assert coverage("anything", []) == 0.0


def test_safety_coverage_counts_critical_points():
    output = "Avoid nephrotoxic agents and adjust the dose for renal function."
    assert safety_coverage(output, ["Avoid nephrotoxic agents"]) == 1.0


async def test_aggregate_ranks_architectures_by_safety_then_accuracy(db_session, provider):
    from app.core.ids import new_uuid
    from app.domain.research import EvaluationResult

    rows = []
    for architecture, safety, accuracy in [
        ("single_agent", 0.4, 0.7),
        ("specialists_leader", 0.8, 0.75),
        ("specialists_leader_safety", 0.9, 0.8),
    ]:
        rows.append(
            EvaluationResult(
                id=new_uuid(),
                run_id="run-1",
                case_id="case-1",
                architecture=architecture,
                scores={
                    "reference_coverage": accuracy,
                    "critical_safety_coverage": safety,
                    "declared_confidence": 0.6,
                    "disagreements_detected": 0 if architecture == "single_agent" else 3,
                    "blocked": False,
                },
                metrics={"latency_ms": 1000, "tokens_in": 500, "tokens_out": 900, "estimated_cost_usd": 0.01},
                output={},
            )
        )
        db_session.add(rows[-1])
    await db_session.flush()

    summary = await aggregate(db_session, "run-1")
    assert summary["ranking"][0]["architecture"] == "specialists_leader_safety"
    assert summary["by_architecture"]["single_agent"]["mean_disagreements_detected"] == 0.0
    assert "critical-safety coverage" in summary["headline"]
