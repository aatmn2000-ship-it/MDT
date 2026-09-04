"""Research dataset export (section 16)."""
from __future__ import annotations

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.deps import DbSession, RequireDeveloper
from app.domain.research import ResearchRecord
from app.services import config_service, research_service

router = APIRouter(prefix="/research", tags=["research"])


@router.get("/records")
async def list_records(db: DbSession, principal: RequireDeveloper, limit: int = 100) -> dict:
    if not await config_service.is_enabled(
        db, config_service.FEATURE_RESEARCH_EXPORT,
        institution_id=principal.institution.id, default=True
    ):
        from app.core.errors import FeatureDisabled

        raise FeatureDisabled("Research export is disabled.")
    rows = (await db.execute(select(ResearchRecord).order_by(ResearchRecord.created_at.desc()).limit(limit))).scalars().all()
    return {
        "records": [
            {
                "case_id": r.case_id,
                "question_type": r.question_type,
                "institution_code": r.institution_code,
                "selected_specialties": r.selected_specialties,
                "contains_patient_data": r.contains_patient_data,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/export.jsonl")
async def export_jsonl(
    db: DbSession, principal: RequireDeveloper, institution_code: str | None = None
) -> Response:
    if not await config_service.is_enabled(
        db, config_service.FEATURE_RESEARCH_EXPORT,
        institution_id=principal.institution.id, default=True
    ):
        from app.core.errors import FeatureDisabled

        raise FeatureDisabled("Research export is disabled.")
    records = await research_service.export_records(db, institution_code=institution_code)
    return Response(
        content=research_service.to_jsonl(records),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": "attachment; filename=mdt_research_records.jsonl"},
    )
