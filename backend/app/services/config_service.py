"""Remote configuration service: feature flags + kill switch.

Sections 4, 23, 30, 31. Flags are resolved server-side on every request, so a
developer change propagates to clients immediately without a new APK. A disabled
agent or feature cannot be overridden by the client.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.config_models import FeatureFlag, SystemStatus
from app.domain.enums import SystemState

settings: Settings = get_settings()

FEATURE_MEDICAL_QUESTION = "FEATURE_MEDICAL_QUESTION"
FEATURE_CLINICAL_SCENARIO = "FEATURE_CLINICAL_SCENARIO"
FEATURE_EVALUATION = "FEATURE_EVALUATION"
FEATURE_LMARENA = "FEATURE_LMARENA"
FEATURE_SAFETY_AGENT = "FEATURE_SAFETY_AGENT"
FEATURE_LEADER_ESCALATION = "FEATURE_LEADER_ESCALATION"
FEATURE_RESEARCH_EXPORT = "FEATURE_RESEARCH_EXPORT"


async def _get_flag_row(
    session: AsyncSession, key: str, institution_id: str | None
) -> FeatureFlag | None:
    if institution_id:
        result = await session.execute(
            select(FeatureFlag).where(
                FeatureFlag.key == key,
                FeatureFlag.scope == "institution",
                FeatureFlag.institution_id == institution_id,
            )
        )
        row = result.scalar_one_or_none()
        if row is not None:
            return row
    result = await session.execute(
        select(FeatureFlag).where(FeatureFlag.key == key, FeatureFlag.scope == "global")
    )
    return result.scalar_one_or_none()


async def is_enabled(
    session: AsyncSession, key: str, *, institution_id: str | None = None, default: bool = False
) -> bool:
    row = await _get_flag_row(session, key, institution_id)
    return row.enabled if row is not None else default


async def set_flag(
    session: AsyncSession,
    key: str,
    enabled: bool,
    *,
    institution_id: str | None = None,
    actor_id: str | None = None,
    note: str | None = None,
    value: dict | None = None,
) -> FeatureFlag:
    scope = "institution" if institution_id else "global"
    result = await session.execute(
        select(FeatureFlag).where(
            FeatureFlag.key == key,
            FeatureFlag.scope == scope,
            FeatureFlag.institution_id == institution_id,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        row = FeatureFlag(key=key, scope=scope, institution_id=institution_id, enabled=enabled)
        session.add(row)
    row.enabled = enabled
    row.updated_by = actor_id
    row.note = note
    if value is not None:
        row.value = value
    await session.flush()
    return row


async def list_flags(session: AsyncSession, institution_id: str | None = None) -> list[FeatureFlag]:
    result = await session.execute(
        select(FeatureFlag).where(
            (FeatureFlag.scope == "global")
            | (FeatureFlag.institution_id == institution_id if institution_id else False)
        ).order_by(FeatureFlag.key)
    )
    return list(result.scalars().all())


async def effective_config(session: AsyncSession, institution_id: str | None) -> dict[str, Any]:
    """Exactly what a client is allowed to see and render."""
    flags = {
        FEATURE_MEDICAL_QUESTION: await is_enabled(
            session, FEATURE_MEDICAL_QUESTION, institution_id=institution_id,
            default=settings.default_feature_medical_question,
        ),
        FEATURE_CLINICAL_SCENARIO: await is_enabled(
            session, FEATURE_CLINICAL_SCENARIO, institution_id=institution_id,
            default=settings.default_feature_clinical_scenario,
        ),
        FEATURE_EVALUATION: await is_enabled(
            session, FEATURE_EVALUATION, institution_id=institution_id, default=settings.evaluation_layer_enabled
        ),
        FEATURE_LMARENA: await is_enabled(
            session, FEATURE_LMARENA, institution_id=institution_id, default=settings.lmarena_enabled
        ),
        FEATURE_SAFETY_AGENT: await is_enabled(
            session, FEATURE_SAFETY_AGENT, institution_id=institution_id, default=settings.safety_agent_enabled
        ),
        FEATURE_LEADER_ESCALATION: await is_enabled(
            session, FEATURE_LEADER_ESCALATION, institution_id=institution_id, default=True
        ),
        FEATURE_RESEARCH_EXPORT: await is_enabled(
            session, FEATURE_RESEARCH_EXPORT, institution_id=institution_id, default=True
        ),
    }
    state, reason = await get_system_state(session, institution_id)
    return {
        "features": flags,
        "system_state": state,
        "system_reason": reason,
        "provider_configured": settings.model_provider_configured,
        "provider_name": settings.model_provider,
        "defaults": {
            "min_agents": settings.min_agents_for_session,
            "max_agents": settings.max_agents_for_session,
        },
    }


async def get_system_state(
    session: AsyncSession, institution_id: str | None = None
) -> tuple[str, str | None]:
    if institution_id:
        result = await session.execute(
            select(SystemStatus).where(
                SystemStatus.scope == "institution", SystemStatus.institution_id == institution_id
            )
        )
        row = result.scalar_one_or_none()
        if row and row.state != SystemState.ACTIVE.value:
            return row.state, row.reason
    result = await session.execute(select(SystemStatus).where(SystemStatus.scope == "global"))
    row = result.scalar_one_or_none()
    if row:
        return row.state, row.reason
    return SystemState.ACTIVE.value, None


async def set_system_state(
    session: AsyncSession,
    state: str,
    *,
    institution_id: str | None = None,
    actor_id: str | None = None,
    reason: str | None = None,
) -> SystemStatus:
    scope = "institution" if institution_id else "global"
    result = await session.execute(
        select(SystemStatus).where(
            SystemStatus.scope == scope, SystemStatus.institution_id == institution_id
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        row = SystemStatus(scope=scope, institution_id=institution_id, state=state)
        session.add(row)
    row.state = state
    row.reason = reason
    row.updated_by = actor_id
    await session.flush()
    return row


async def assert_operational(session: AsyncSession, institution_id: str | None) -> None:
    """Kill-switch enforcement: raises when the system is disabled."""
    from app.core.errors import SystemDisabled

    state, reason = await get_system_state(session, institution_id)
    if state == SystemState.DISABLED.value:
        raise SystemDisabled(
            "The MDT platform has been disabled by the administrator.",
            details={"reason": reason},
        )
