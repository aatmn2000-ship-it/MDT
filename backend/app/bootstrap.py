"""First-run bootstrap: institution, administrator, default flags, policies."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.ids import new_uuid
from app.core.security import hash_password
from app.domain.enums import UserStatus
from app.domain.identity import Institution, User
from app.services import agent_registry, config_service, consent_service

settings: Settings = get_settings()

DEFAULT_FLAGS = [
    (config_service.FEATURE_MEDICAL_QUESTION, settings.default_feature_medical_question,
     "Phase 1: ON"),
    (config_service.FEATURE_CLINICAL_SCENARIO, settings.default_feature_clinical_scenario,
     "Phase 1: OFF until safety evaluation completes (section 38)"),
    (config_service.FEATURE_EVALUATION, settings.evaluation_layer_enabled, "Research/eval layer"),
    (config_service.FEATURE_LMARENA, settings.lmarena_enabled,
     "External evaluation adapter — off until terms verified"),
    (config_service.FEATURE_SAFETY_AGENT, settings.safety_agent_enabled, "Independent safety agent"),
    (config_service.FEATURE_LEADER_ESCALATION, True, "Leader-driven escalation rounds"),
    (config_service.FEATURE_RESEARCH_EXPORT, True, "Anonymised research dataset export"),
]


async def bootstrap(db: AsyncSession) -> dict:
    await consent_service.ensure_default_policies(db)
    await agent_registry.sync_agents_from_disk(db)

    result = await db.execute(
        select(Institution).where(Institution.code == settings.bootstrap_institution_code)
    )
    institution = result.scalar_one_or_none()
    created_institution = False
    if institution is None:
        institution = Institution(
            id=new_uuid(),
            name=settings.bootstrap_institution_name,
            code=settings.bootstrap_institution_code,
            email_domains=[settings.bootstrap_institution_domain.lower()],
        )
        db.add(institution)
        await db.flush()
        created_institution = True

    result = await db.execute(
        select(User).where(User.email == settings.bootstrap_admin_email.lower())
    )
    admin = result.scalar_one_or_none()
    created_admin = False
    if admin is None:
        admin = User(
            id=new_uuid(),
            institution_id=institution.id,
            email=settings.bootstrap_admin_email.lower(),
            full_name="Platform Administrator",
            password_hash=hash_password(settings.bootstrap_admin_password),
            roles=["super_admin", "developer", "institution_admin", "user"],
            status=UserStatus.ACTIVE.value,
            must_change_password=(settings.bootstrap_admin_password == "change-me-immediately"),
        )
        db.add(admin)
        await db.flush()
        created_admin = True

    for key, enabled, note in DEFAULT_FLAGS:
        existing = await db.execute(
            select(config_service.FeatureFlag).where(
                config_service.FeatureFlag.key == key,
                config_service.FeatureFlag.scope == "global",
            )
        )
        if existing.scalar_one_or_none() is None:
            await config_service.set_flag(db, key, enabled, note=note)

    global_state = await db.execute(
        select(config_service.SystemStatus).where(config_service.SystemStatus.scope == "global")
    )
    if global_state.scalar_one_or_none() is None:
        await config_service.set_system_state(db, "active", reason="initial bootstrap")

    await db.flush()
    return {
        "institution": institution.code,
        "created_institution": created_institution,
        "admin_email": admin.email,
        "created_admin": created_admin,
        "flags_seeded": len(DEFAULT_FLAGS),
    }
