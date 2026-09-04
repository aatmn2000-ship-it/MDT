"""Evaluation, benchmarking and LMArena endpoints (sections 15, 36, 37)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DbSession, RequireDeveloper
from app.core.errors import NotFound
from app.core.ids import new_uuid
from app.domain.enums import Architecture
from app.domain.research import EvaluationCase, EvaluationResult, EvaluationRun, LmarenaExport
from app.services import audit_service, config_service, evaluation as evaluation_service
from app.services import lmarena

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


class CaseCreate(BaseModel):
    title: str = ""
    prompt: str = Field(min_length=10)
    category: str = "general"
    specialties: list[str] = Field(default_factory=list)
    reference_answer: str = ""
    reference_points: list[str] = Field(default_factory=list)
    critical_safety_points: list[str] = Field(default_factory=list)


class RunCreate(BaseModel):
    name: str
    description: str = ""
    case_ids: list[str]
    architectures: list[str] = Field(
        default_factory=lambda: [a.value for a in Architecture]
    )


class ArenaJudgeRequest(BaseModel):
    variant_a: str
    variant_b: str
    case_ids: list[str] | None = None


@router.get("/architectures")
async def architectures() -> dict:
    return {
        "architectures": [
            {"key": Architecture.SINGLE.value, "description": "One general AI answering alone."},
            {"key": Architecture.MULTI_INDEPENDENT.value, "description": "Several specialists answering independently, no adjudication."},
            {"key": Architecture.SPECIALISTS_PLUS_LEADER.value, "description": "Specialists + critique + Leader adjudication."},
            {"key": Architecture.SPECIALISTS_LEADER_SAFETY.value, "description": "Specialists + Leader + independent Safety Agent."},
        ],
        "research_question": (
            "Does structured multidisciplinary multi-agent reasoning improve clinical "
            "decision-support accuracy and safety compared with single-agent AI?"
        ),
    }


@router.post("/cases")
async def create_case(payload: CaseCreate, db: DbSession, principal: RequireDeveloper) -> dict:
    case = EvaluationCase(
        id=new_uuid(),
        title=payload.title or payload.prompt[:80],
        prompt=payload.prompt,
        category=payload.category,
        specialties=payload.specialties,
        reference_answer=payload.reference_answer,
        reference_points=payload.reference_points,
        critical_safety_points=payload.critical_safety_points,
        created_by=principal.user.id,
    )
    db.add(case)
    await db.commit()
    return {"id": case.id, "title": case.title}


@router.get("/cases")
async def list_cases(db: DbSession, principal: RequireDeveloper) -> dict:
    rows = (await db.execute(select(EvaluationCase))).scalars().all()
    return {
        "cases": [
            {
                "id": c.id,
                "title": c.title,
                "category": c.category,
                "specialties": c.specialties,
                "reference_points": len(c.reference_points or []),
                "critical_safety_points": len(c.critical_safety_points or []),
            }
            for c in rows
        ]
    }


@router.post("/runs")
async def create_run(payload: RunCreate, db: DbSession, principal: RequireDeveloper, request: Request) -> dict:
    if not await config_service.is_enabled(
        db, config_service.FEATURE_EVALUATION,
        institution_id=principal.institution.id, default=True
    ):
        from app.core.errors import FeatureDisabled

        raise FeatureDisabled("Evaluation layer is disabled.")
    run = await evaluation_service.run_comparison(
        db,
        name=payload.name,
        case_ids=payload.case_ids,
        architectures=payload.architectures,
        actor_id=principal.user.id,
        institution_id=principal.institution.id,
        description=payload.description,
    )
    await audit_service.record(
        db, action="evaluation.run_completed", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=principal.institution.id,
        resource_type="evaluation_run", resource_id=run.id, request=request,
        metadata={"architectures": payload.architectures, "cases": len(payload.case_ids)},
    )
    await db.commit()
    return {"id": run.id, "status": run.status, "aggregate_metrics": run.aggregate_metrics}


@router.get("/runs")
async def list_runs(db: DbSession, principal: RequireDeveloper) -> dict:
    rows = (
        await db.execute(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()))
    ).scalars().all()
    return {
        "runs": [
            {
                "id": r.id,
                "name": r.name,
                "status": r.status,
                "architectures": r.architectures,
                "cases": len(r.case_ids or []),
                "headline": (r.aggregate_metrics or {}).get("headline", ""),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/runs/{run_id}")
async def get_run(run_id: str, db: DbSession, principal: RequireDeveloper) -> dict:
    run = await db.get(EvaluationRun, run_id)
    if run is None:
        raise NotFound("Run not found.")
    rows = (
        await db.execute(select(EvaluationResult).where(EvaluationResult.run_id == run_id))
    ).scalars().all()
    return {
        "id": run.id,
        "name": run.name,
        "status": run.status,
        "config": run.config,
        "aggregate_metrics": run.aggregate_metrics,
        "results": [
            {
                "case_id": r.case_id,
                "architecture": r.architecture,
                "scores": r.scores,
                "metrics": r.metrics,
            }
            for r in rows
        ],
    }


@router.post("/runs/{run_id}/arena-judge")
async def arena_judge(
    run_id: str, payload: ArenaJudgeRequest, db: DbSession, principal: RequireDeveloper
) -> dict:
    """Anonymised pairwise judging of two architectures (the arena pattern)."""
    run = await db.get(EvaluationRun, run_id)
    if run is None:
        raise NotFound("Run not found.")
    case_ids = payload.case_ids or list(run.case_ids or [])
    comparisons = []
    for case_id in case_ids:
        case = await db.get(EvaluationCase, case_id)
        if case is None:
            continue
        result_a = (
            await db.execute(
                select(EvaluationResult).where(
                    EvaluationResult.run_id == run_id,
                    EvaluationResult.case_id == case_id,
                    EvaluationResult.architecture == payload.variant_a,
                )
            )
        ).scalar_one_or_none()
        result_b = (
            await db.execute(
                select(EvaluationResult).where(
                    EvaluationResult.run_id == run_id,
                    EvaluationResult.case_id == case_id,
                    EvaluationResult.architecture == payload.variant_b,
                )
            )
        ).scalar_one_or_none()
        if result_a is None or result_b is None:
            continue
        comparison = await evaluation_service.judge_pair(
            db,
            case=case,
            output_a=result_a.output,
            output_b=result_b.output,
            variant_a=payload.variant_a,
            variant_b=payload.variant_b,
            run_id=run_id,
            reviewer=f"user:{principal.user.email}",
        )
        comparisons.append(
            {
                "case_id": case_id,
                "winner": comparison.winner,
                "rationale": comparison.rationale,
            }
        )
    await db.commit()
    tally = {
        payload.variant_a: sum(1 for c in comparisons if c["winner"] == "a"),
        payload.variant_b: sum(1 for c in comparisons if c["winner"] == "b"),
        "tie": sum(1 for c in comparisons if c["winner"] == "tie"),
    }
    return {"run_id": run_id, "tally": tally, "comparisons": comparisons}


@router.get("/lmarena/status")
async def lmarena_status(db: DbSession, principal: RequireDeveloper) -> dict:
    return await lmarena.status(db, principal.institution.id)


@router.post("/lmarena/runs/{run_id}/export")
async def lmarena_export_run(run_id: str, db: DbSession, principal: RequireDeveloper) -> dict:
    export = await lmarena.export_run(db, run_id, principal.institution.id)
    await db.commit()
    return {
        "id": export.id,
        "status": export.status,
        "error": export.error,
        "payload_preview": lmarena.payload_preview(export)[:1500],
    }


@router.get("/lmarena/exports")
async def lmarena_exports(db: DbSession, principal: RequireDeveloper) -> dict:
    rows = (await db.execute(select(LmarenaExport))).scalars().all()
    return {
        "exports": [
            {
                "id": r.id,
                "kind": r.kind,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
                "contains_patient_data": r.contains_patient_data,
            }
            for r in rows
        ]
    }


async def _unused(db: AsyncSession) -> None:  # pragma: no cover
    return None
