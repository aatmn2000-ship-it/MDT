"""Specialty agent registry (plan sections 4, 5, 32, 42).

Specialties are data, not code: dropping a new YAML file into
app/agents/specialties registers a new agent. Activation is controlled by the
developer (AgentConfig.enabled / status) and cannot be overridden by the client.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.config_models import AgentConfig
from app.domain.enums import AgentStatus
from app.services.prompt_registry import SPECIALTY_DIR

settings: Settings = get_settings()


def load_specialty_files(specialty_dir: Path = SPECIALTY_DIR) -> list[dict[str, Any]]:
    definitions = []
    for path in sorted(specialty_dir.glob("*.yaml")):
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        if data.get("agent_key"):
            definitions.append(data)
    return definitions


async def sync_agents_from_disk(session: AsyncSession, *, reset_disabled: bool = False) -> int:
    """Ensure every on-disk specialty exists in the database (idempotent)."""
    created = 0
    for definition in load_specialty_files():
        result = await session.execute(
            select(AgentConfig).where(AgentConfig.agent_key == definition["agent_key"])
        )
        agent = result.scalar_one_or_none()
        if agent is None:
            agent = AgentConfig(
                agent_key=definition["agent_key"],
                display_name=definition.get("display_name", definition["agent_key"].title()),
                specialty=definition.get("specialty", definition["agent_key"].title()),
                focus_areas=definition.get("focus_areas", []),
                agent_version=definition.get("agent_version", "1.0"),
                prompt_version=definition.get("prompt_version", "1"),
                status=AgentStatus.ACTIVE.value if definition.get("enabled", True) else AgentStatus.DISABLED.value,
                enabled=bool(definition.get("enabled", True)),
                critical_default=bool(definition.get("critical_default", False)),
                model=definition.get("model", "") or settings.model_name,
                model_version=definition.get("model_version", "") or settings.model_name,
                settings={"red_flags": definition.get("red_flags", [])},
            )
            session.add(agent)
            created += 1
        else:
            # Definition files are the source of truth for scope/focus only;
            # activation state is a developer decision stored in the DB.
            agent.focus_areas = definition.get("focus_areas", agent.focus_areas)
            agent.display_name = definition.get("display_name", agent.display_name)
            agent.settings = {**(agent.settings or {}), "red_flags": definition.get("red_flags", [])}
            if reset_disabled:
                agent.enabled = bool(definition.get("enabled", True))
    await session.flush()
    return created


async def list_agents(session: AsyncSession, *, include_disabled: bool = True) -> list[AgentConfig]:
    stmt = select(AgentConfig).order_by(AgentConfig.display_name)
    if not include_disabled:
        stmt = stmt.where(AgentConfig.enabled.is_(True), AgentConfig.status == AgentStatus.ACTIVE.value)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_agent(session: AsyncSession, agent_key: str) -> AgentConfig | None:
    result = await session.execute(select(AgentConfig).where(AgentConfig.agent_key == agent_key))
    return result.scalar_one_or_none()


def availability(agent: AgentConfig) -> dict[str, Any]:
    """Client-facing availability (section 5): user cannot override this."""
    if not agent.enabled or agent.status == AgentStatus.DISABLED.value:
        state, label = "unavailable", "Temporarily unavailable"
    elif agent.status == AgentStatus.DEGRADED.value:
        state, label = "degraded", "Degraded - may be slow"
    elif agent.status == AgentStatus.EXPERIMENTAL.value:
        state, label = "experimental", "Research use only"
    else:
        state, label = "available", "Available"
    return {
        "agent_key": agent.agent_key,
        "display_name": agent.display_name,
        "specialty": agent.specialty,
        "focus_areas": agent.focus_areas or [],
        "state": state,
        "availability_label": label,
        "selectable": state == "available",
        "agent_version": agent.agent_version,
        "model": agent.model,
        "model_version": agent.model_version,
        "prompt_version": agent.prompt_version,
        "safety_score": agent.safety_score,
        "evaluation_score": agent.evaluation_score,
    }
