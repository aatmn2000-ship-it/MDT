"""Specialty agent registry endpoints (sections 5, 32)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.api.deps import CurrentPrincipal, DbSession, RequireDeveloper
from app.core.errors import NotFound
from app.services import agent_registry, audit_service

router = APIRouter(prefix="/agents", tags=["agents"])


class AgentUpdate(BaseModel):
    enabled: bool | None = None
    status: str | None = None
    model: str | None = None
    agent_version: str | None = None
    safety_score: float | None = None
    evaluation_score: float | None = None


@router.get("")
async def list_agents(db: DbSession, principal: CurrentPrincipal) -> dict:
    """Availability is server-decided; the client cannot override it."""
    agents = await agent_registry.list_agents(db)
    return {
        "agents": [agent_registry.availability(a) for a in agents],
        "selectable_count": sum(1 for a in agents if agent_registry.availability(a)["selectable"]),
    }


@router.get("/{agent_key}")
async def get_agent(agent_key: str, db: DbSession, principal: CurrentPrincipal) -> dict:
    agent = await agent_registry.get_agent(db, agent_key)
    if agent is None:
        raise NotFound("Agent not found.")
    return agent_registry.availability(agent)


@router.post("/sync")
async def sync_agents(db: DbSession, principal: RequireDeveloper, request: Request) -> dict:
    created = await agent_registry.sync_agents_from_disk(db)
    await audit_service.record(
        db, action="agents.synced", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=principal.institution.id,
        resource_type="agent", metadata={"created": created}, request=request,
    )
    await db.commit()
    return {"created": created}


@router.patch("/{agent_key}")
async def update_agent(
    agent_key: str, payload: AgentUpdate, db: DbSession, principal: RequireDeveloper, request: Request
) -> dict:
    agent = await agent_registry.get_agent(db, agent_key)
    if agent is None:
        raise NotFound("Agent not found.")
    changes = payload.model_dump(exclude_none=True)
    for key, value in changes.items():
        setattr(agent, key, value)
    await audit_service.record(
        db, action="agents.updated", actor_user_id=principal.user.id,
        actor_email=principal.user.email, institution_id=principal.institution.id,
        resource_type="agent", resource_id=agent_key, severity="review", request=request,
        metadata=changes,
    )
    await db.commit()
    return agent_registry.availability(agent)
