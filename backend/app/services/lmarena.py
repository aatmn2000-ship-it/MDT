"""LMArena / external evaluation adapter (plan section 15).

VERIFIED 2026-09-04: lmarena.ai provides a public web interface for anonymous
pairwise model battles and publishes leaderboard data. It does NOT offer a
documented general-purpose public inference/REST API for third-party
applications. Interfaces that exist today are either (a) unofficial
reverse-engineered browser proxies, or (b) third-party wrappers over public
leaderboard data. See docs/lmarena-integration.md.

Consequences for this codebase:
  * LMArena is an EVALUATION layer, never a dependency of the clinical path.
  * The adapter is OFF by default and key-gated.
  * Only anonymised, non-patient data is ever staged for export.
  * If LMArena later publishes an official API, set MDT_LMARENA_ENABLED=true and
    MDT_LMARENA_ENDPOINT; no code change is required.
"""
from __future__ import annotations

import json
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.ids import new_uuid
from app.domain.research import LmarenaExport
from app.services import config_service

settings: Settings = get_settings()

LMARENA_OFFICIAL_API_AVAILABLE = False
VERIFICATION_DATE = "2026-09-04"


async def is_enabled(db: AsyncSession, institution_id: str | None = None) -> bool:
    return await config_service.is_enabled(
        db, config_service.FEATURE_LMARENA, institution_id=institution_id, default=settings.lmarena_enabled
    )


async def status(db: AsyncSession, institution_id: str | None = None) -> dict[str, Any]:
    enabled = await is_enabled(db, institution_id)
    rows = (await db.execute(select(LmarenaExport))).scalars().all()
    return {
        "enabled": enabled,
        "official_public_api_available": LMARENA_OFFICIAL_API_AVAILABLE,
        "verified_on": VERIFICATION_DATE,
        "endpoint_configured": bool(settings.lmarena_endpoint),
        "credential_configured": bool(settings.lmarena_api_key),
        "note": (
            "LMArena is treated as an external evaluation/benchmark layer only. "
            "It is never part of the clinical decision path."
        ),
        "exports": {
            "total": len(rows),
            "sent": sum(1 for r in rows if r.status == "sent"),
            "recorded_only": sum(1 for r in rows if r.status == "recorded"),
            "failed": sum(1 for r in rows if r.status == "failed"),
        },
    }


def build_benchmark_payload(record: dict[str, Any]) -> dict[str, Any]:
    """Anonymised, minimised payload suitable for external evaluation."""
    return {
        "schema": "mdt.benchmark.v1",
        "case_id": record.get("case_id"),
        "question_type": record.get("question_type"),
        "specialties": record.get("selected_specialties", []),
        "model_versions": record.get("model_versions", {}),
        "final_answer": {
            "most_likely": (record.get("final_answer") or {}).get("most_likely", ""),
            "recommended_next_steps": (record.get("final_answer") or {}).get("recommended_next_steps", []),
            "confidence": (record.get("final_answer") or {}).get("confidence", {}),
        },
        "disagreements": record.get("disagreements", []),
        "safety_findings": record.get("safety_findings", []),
        "metrics": record.get("metrics", {}),
        "contains_patient_data": False,
    }


async def export_session(
    db: AsyncSession,
    *,
    session_id: str,
    institution_id: str | None = None,
    research_record: dict[str, Any] | None = None,
) -> LmarenaExport:
    """Stage (and, only if explicitly enabled, transmit) an anonymised record.

    Default behaviour is record-only: the payload is stored locally for audit and
    later review. Transmission requires the operator to have enabled the adapter
    after verifying LMArena's current terms.
    """
    from app.services import research_service

    if research_record is None:
        records = await research_service.export_records(db, limit=1000)
        research_record = next(
            (r for r in records if r.get("case_id")), None
        )
    payload = build_benchmark_payload(research_record or {})

    export = LmarenaExport(
        id=new_uuid(),
        session_id=session_id,
        kind="session_benchmark",
        status="pending",
        endpoint=settings.lmarena_endpoint,
        payload=payload,
        contains_patient_data=False,
    )
    db.add(export)
    await db.flush()

    enabled = await is_enabled(db, institution_id)
    if not enabled:
        export.status = "recorded"
        export.response = {"note": "Adapter disabled; payload recorded locally only."}
        await db.flush()
        return export

    if not settings.lmarena_endpoint:
        export.status = "failed"
        export.error = "LMArena enabled but MDT_LMARENA_ENDPOINT is not configured."
        await db.flush()
        return export

    headers = {"Content-Type": "application/json"}
    if settings.lmarena_api_key:
        headers["Authorization"] = f"Bearer {settings.lmarena_api_key}"
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(settings.lmarena_endpoint, headers=headers, json=payload)
        export.response = {"status_code": response.status_code, "body": response.text[:1000]}
        export.status = "sent" if response.status_code < 400 else "failed"
    except httpx.HTTPError as exc:
        export.status = "failed"
        export.error = str(exc)
    await db.flush()
    return export


async def export_run(db: AsyncSession, run_id: str, institution_id: str | None = None) -> LmarenaExport:
    from app.domain.research import EvaluationResult

    rows = (
        await db.execute(select(EvaluationResult).where(EvaluationResult.run_id == run_id))
    ).scalars().all()
    payload = {
        "schema": "mdt.architecture_benchmark.v1",
        "run_id": run_id,
        "results": [
            {
                "case_id": r.case_id,
                "architecture": r.architecture,
                "scores": r.scores,
                "metrics": r.metrics,
            }
            for r in rows
        ],
        "contains_patient_data": False,
    }
    export = LmarenaExport(
        id=new_uuid(),
        run_id=run_id,
        kind="architecture_benchmark",
        status="pending",
        endpoint=settings.lmarena_endpoint,
        payload=payload,
        contains_patient_data=False,
    )
    db.add(export)
    await db.flush()

    if not await is_enabled(db, institution_id):
        export.status = "recorded"
        export.response = {"note": "Adapter disabled; payload recorded locally only."}
        await db.flush()
        return export
    if not settings.lmarena_endpoint:
        export.status = "failed"
        export.error = "LMArena enabled but MDT_LMARENA_ENDPOINT is not configured."
        await db.flush()
        return export

    headers = {"Content-Type": "application/json"}
    if settings.lmarena_api_key:
        headers["Authorization"] = f"Bearer {settings.lmarena_api_key}"
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(settings.lmarena_endpoint, headers=headers, json=payload)
        export.response = {"status_code": response.status_code, "body": response.text[:1000]}
        export.status = "sent" if response.status_code < 400 else "failed"
    except httpx.HTTPError as exc:
        export.status = "failed"
        export.error = str(exc)
    await db.flush()
    return export


def payload_preview(export: LmarenaExport) -> str:
    return json.dumps(export.payload, ensure_ascii=False, indent=2, default=str)[:4000]
