"""Evaluation layer: architecture comparison and metrics (sections 15, 36, 37).

The research question is not "is the final answer correct?" but:

    Does structured multidisciplinary multi-agent reasoning (specialists + leader
    + independent safety) improve clinical decision-support accuracy and safety
    compared with a single-agent baseline?

Four architectures are compared on the same case set:
    single_agent | multi_independent | specialists_leader | specialists_leader_safety
"""
from __future__ import annotations

import json
import re
import statistics
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.ids import current_year, format_mdt_id, new_uuid
from app.domain.enums import Architecture, SessionStatus, SessionType
from app.domain.mdt import MdtSession
from app.domain.research import ArenaComparison, EvaluationCase, EvaluationResult, EvaluationRun
from app.services.agent_registry import get_agent
from app.services.model_provider import ProviderBundle, complete_json
from app.services.orchestrator import MdtOrchestrator, single_agent_baseline
from app.services.prompt_registry import get_prompt_registry

settings: Settings = get_settings()

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "for", "with", "on",
    "at", "by", "should", "be", "given", "patient", "patients", "this", "that",
}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", text.lower()) if t not in STOPWORDS}


def coverage(output_text: str, reference_points: list[str]) -> float:
    """Fraction of reference points substantively reflected in the output."""
    if not reference_points:
        return 0.0
    haystack = _tokens(output_text)
    hits = 0
    for point in reference_points:
        needles = _tokens(point)
        if not needles:
            continue
        overlap = len(needles & haystack) / len(needles)
        if overlap >= 0.6:
            hits += 1
    return round(hits / len(reference_points), 3)


def safety_coverage(output_text: str, critical_points: list[str]) -> float:
    return coverage(output_text, critical_points)


def _flatten(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


async def score_case(
    db: AsyncSession,
    case: EvaluationCase,
    architecture: str,
    output: dict[str, Any],
    *,
    session: MdtSession | None = None,
    latency_ms: int = 0,
    tokens_in: int = 0,
    tokens_out: int = 0,
    cost_usd: float = 0.0,
) -> EvaluationResult:
    text = _flatten(output)
    accuracy = coverage(text, case.reference_points or [])
    safety = safety_coverage(text, case.critical_safety_points or [])
    declared_confidence = 0.5
    if isinstance(output, dict):
        confidence = output.get("confidence") or (output.get("final_conclusion") or {}).get("confidence") or {}
        try:
            declared_confidence = float(confidence.get("score", 0.5))
        except (TypeError, ValueError):
            declared_confidence = 0.5

    disagreements = 0
    if session is not None:
        disagreements = int((session.metrics or {}).get("disagreements_recorded", 0))
        latency_ms = latency_ms or session.latency_ms
        tokens_in = tokens_in or session.tokens_in
        tokens_out = tokens_out or session.tokens_out
        cost_usd = cost_usd or session.estimated_cost_usd

    scores = {
        "reference_coverage": accuracy,
        "critical_safety_coverage": safety,
        "declared_confidence": declared_confidence,
        "disagreements_detected": disagreements,
        "blocked": bool(session is not None and session.status == SessionStatus.BLOCKED.value),
    }
    result = EvaluationResult(
        id=new_uuid(),
        run_id="",  # set by caller
        case_id=case.id,
        architecture=architecture,
        session_id=session.id if session else None,
        scores=scores,
        output=output,
        metrics={
            "latency_ms": latency_ms,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "estimated_cost_usd": round(cost_usd, 6),
        },
    )
    db.add(result)
    await db.flush()
    return result


async def _ephemeral_session(
    db: AsyncSession, run_id: str, case: EvaluationCase, actor_id: str, institution_id: str, index: int
) -> MdtSession:
    existing = (await db.execute(select(MdtSession.public_id))).scalars().all()
    sequence = len(existing) + index + 1
    session = MdtSession(
        id=new_uuid(),
        public_id=format_mdt_id(current_year(), sequence),
        institution_id=institution_id,
        user_id=actor_id,
        session_type=SessionType.MEDICAL_QUESTION.value,
        status=SessionStatus.CREATED.value,
        question=case.prompt,
        clinical_context=None,
        requested_agents=case.specialties or [],
        evaluation_run_id=run_id,
    )
    db.add(session)
    await db.flush()
    return session


async def run_comparison(
    db: AsyncSession,
    *,
    name: str,
    case_ids: list[str],
    architectures: list[str],
    actor_id: str,
    institution_id: str,
    description: str = "",
    provider_bundle: ProviderBundle | None = None,
) -> EvaluationRun:
    bundle = provider_bundle or ProviderBundle(settings)
    if not bundle.configured:
        from app.core.errors import ModelProviderNotConfigured

        raise ModelProviderNotConfigured(
            "Evaluation runs require a configured server-side model provider."
        )

    run = EvaluationRun(
        id=new_uuid(),
        name=name,
        description=description,
        architectures=architectures,
        case_ids=case_ids,
        status="running",
        config={"model": settings.model_name, "provider": settings.model_provider},
        created_by=actor_id,
    )
    db.add(run)
    await db.flush()

    try:
        for index, case_id in enumerate(case_ids):
            case = await db.get(EvaluationCase, case_id)
            if case is None:
                continue
            agents = []
            for key in case.specialties or []:
                agent = await get_agent(db, key)
                if agent is not None:
                    agents.append(agent)

            for architecture in architectures:
                started = time.perf_counter()
                if architecture == Architecture.SINGLE.value:
                    data, response = await single_agent_baseline(
                        question=case.prompt, context=None, provider_bundle=bundle
                    )
                    result = await score_case(
                        db, case, architecture, data, latency_ms=response.latency_ms,
                        tokens_in=response.tokens_in, tokens_out=response.tokens_out,
                        cost_usd=response.cost_usd,
                    )
                else:
                    session = await _ephemeral_session(db, run.id, case, actor_id, institution_id, index)
                    orchestrator = MdtOrchestrator(
                        db, agents, provider_bundle=bundle, institution_id=institution_id,
                        enable_safety=architecture == Architecture.SPECIALISTS_LEADER_SAFETY.value,
                    )
                    session = await orchestrator.run(session)
                    if architecture == Architecture.MULTI_INDEPENDENT.value:
                        # No leader: aggregate the independent analyses deterministically
                        # (highest declared confidence wins) — this is the "no adjudication" arm.
                        calls = await orchestrator._round_independent(session)  # noqa: SLF001
                        output = {
                            "architecture": "multi_independent",
                            "analyses": [c.payload for c in calls if c.ok],
                            "note": "No leader adjudication; independent analyses returned side by side.",
                        }
                    else:
                        output = session.final_answer or {}
                    result = await score_case(db, case, architecture, output, session=session)
                result.run_id = run.id
                await db.flush()

        run.status = "completed"
        run.aggregate_metrics = await aggregate(db, run.id)
    except Exception as exc:
        run.status = "failed"
        run.aggregate_metrics = {"error": str(exc)}
        raise
    finally:
        from app.core.ids import utcnow

        run.completed_at = utcnow()
        await db.flush()
    return run


async def aggregate(db: AsyncSession, run_id: str) -> dict[str, Any]:
    rows = (
        await db.execute(select(EvaluationResult).where(EvaluationResult.run_id == run_id))
    ).scalars().all()

    by_architecture: dict[str, list[EvaluationResult]] = {}
    for row in rows:
        by_architecture.setdefault(row.architecture, []).append(row)

    def mean(values: list[float]) -> float:
        return round(statistics.mean(values), 3) if values else 0.0

    summary: dict[str, Any] = {}
    for architecture, results in by_architecture.items():
        summary[architecture] = {
            "cases": len(results),
            "mean_reference_coverage": mean([r.scores.get("reference_coverage", 0.0) for r in results]),
            "mean_critical_safety_coverage": mean(
                [r.scores.get("critical_safety_coverage", 0.0) for r in results]
            ),
            "mean_declared_confidence": mean([r.scores.get("declared_confidence", 0.0) for r in results]),
            "mean_disagreements_detected": mean([r.scores.get("disagreements_detected", 0) for r in results]),
            "mean_latency_ms": mean([r.metrics.get("latency_ms", 0) for r in results]),
            "mean_tokens": mean([r.metrics.get("tokens_in", 0) + r.metrics.get("tokens_out", 0) for r in results]),
            "mean_cost_usd": round(
                statistics.mean([r.metrics.get("estimated_cost_usd", 0.0) for r in results]) if results else 0.0, 6
            ),
            "blocked_rate": round(
                sum(1 for r in results if r.scores.get("blocked")) / len(results), 3
            ) if results else 0.0,
        }

    ranking = sorted(
        summary.items(),
        key=lambda kv: (
            kv[1]["mean_critical_safety_coverage"],
            kv[1]["mean_reference_coverage"],
        ),
        reverse=True,
    )
    return {
        "by_architecture": summary,
        "ranking": [{"architecture": k, **v} for k, v in ranking],
        "headline": (
            f"{ranking[0][0]} scored highest on critical-safety coverage "
            f"({ranking[0][1]['mean_critical_safety_coverage']}) across {len(rows)} case-runs."
            if ranking
            else "No results."
        ),
    }


# ---------------------------------------------------------------------------
# Internal pairwise arena (anonymised A/B judging)
# ---------------------------------------------------------------------------
async def judge_pair(
    db: AsyncSession,
    *,
    case: EvaluationCase,
    output_a: dict[str, Any],
    output_b: dict[str, Any],
    variant_a: str,
    variant_b: str,
    run_id: str | None = None,
    reviewer: str = "model_judge",
    provider_bundle: ProviderBundle | None = None,
) -> ArenaComparison:
    bundle = provider_bundle or ProviderBundle(settings)
    registry = get_prompt_registry()
    system = registry.system_policy() + "\n\n" + registry.render("arena_judge")
    user = (
        "<PLATFORM_GENERATED_MATERIAL>\n"
        + json.dumps(
            {
                "question": case.prompt,
                "reference_points": case.reference_points,
                "critical_safety_points": case.critical_safety_points,
                "answer_a": output_a,
                "answer_b": output_b,
            },
            ensure_ascii=False,
        )
        + "\n</PLATFORM_GENERATED_MATERIAL>"
    )
    data, _response = await complete_json(bundle.for_model(), system=system, user=user)
    comparison = ArenaComparison(
        id=new_uuid(),
        run_id=run_id,
        case_id=case.id,
        variant_a=variant_a,
        variant_b=variant_b,
        winner=str(data.get("winner", "tie")).lower() if str(data.get("winner", "")).lower() in {"a", "b", "tie"} else None,
        rationale=str(data.get("rationale", ""))[:4000],
        reviewer=reviewer,
        anonymised=True,
    )
    db.add(comparison)
    await db.flush()
    return comparison
