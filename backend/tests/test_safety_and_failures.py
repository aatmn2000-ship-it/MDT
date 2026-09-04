"""Safety blocking, failure isolation and stop/escalate behaviour."""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_uuid
from app.domain.config_models import AgentConfig
from app.domain.mdt import AgentMessage, MdtSession
from app.services.model_provider import ProviderBundle
from app.services.orchestrator import MdtOrchestrator

from tests.test_protocol import make_session  # reuse fixture helpers


def make_agent(key: str, name: str) -> AgentConfig:
    return AgentConfig(
        id=new_uuid(),
        agent_key=key,
        display_name=name,
        specialty=name,
        focus_areas=["focus"],
        model="scripted-test-double",
        model_version="test-1.0",
        agent_version="1.0",
        prompt_version="1",
        status="active",
        enabled=True,
    )


async def test_critical_safety_finding_blocks_finalisation(db_session: AsyncSession, provider):
    provider.block = True
    agents = [make_agent("cardiology", "Cardiology"), make_agent("nephrology", "Nephrology")]
    session = make_session()
    db_session.add(session)
    await db_session.flush()

    orchestrator = MdtOrchestrator(
        db_session, agents, provider_bundle=ProviderBundle(provider=provider), institution_id="institution-1"
    )
    session = await orchestrator.run(session)

    assert session.status == "blocked"
    assert session.safety_outcome == "blocked"
    assert session.final_answer["title"] == "FINALIZATION BLOCKED"
    assert session.final_answer["critical_findings"]


async def test_agent_failure_is_isolated(db_session: AsyncSession, provider):
    """One failing agent degrades the session; the others still complete."""
    provider.failing_agents = {"cardiology"}
    agents = [
        make_agent("cardiology", "Cardiology"),
        make_agent("nephrology", "Nephrology"),
        make_agent("clinical_pharmacology", "Clinical Pharmacology"),
    ]
    session = make_session()
    db_session.add(session)
    await db_session.flush()

    orchestrator = MdtOrchestrator(
        db_session, agents, provider_bundle=ProviderBundle(provider=provider), institution_id="institution-1"
    )
    session = await orchestrator.run(session)
    await db_session.flush()

    assert session.status == "completed"
    assert "cardiology" not in session.active_agents
    assert set(session.active_agents) == {"nephrology", "clinical_pharmacology"}
    assert any("unavailable" in w for w in session.warnings)
    assert len(session.final_answer["degraded_agents"]) == 1

    failed = (
        await db_session.execute(
            sa.select(AgentMessage).where(
                AgentMessage.session_id == session.id, AgentMessage.status == "error"
            )
        )
    ).scalars().all()
    assert failed and failed[0].agent_key == "cardiology"


async def test_all_agents_failing_fails_the_session(db_session: AsyncSession, provider):
    provider.failing_agents = {"cardiology", "nephrology"}
    agents = [make_agent("cardiology", "Cardiology"), make_agent("nephrology", "Nephrology")]
    session = make_session()
    db_session.add(session)
    await db_session.flush()

    orchestrator = MdtOrchestrator(
        db_session, agents, provider_bundle=ProviderBundle(provider=provider), institution_id="institution-1"
    )
    session = await orchestrator.run(session)

    assert session.status == "failed"
    assert session.final_answer["status"] == "failed"


async def test_leader_stop_signal_prevents_a_conclusion(db_session: AsyncSession, provider):
    provider.stop = True
    agents = [make_agent("cardiology", "Cardiology"), make_agent("nephrology", "Nephrology")]
    session = make_session()
    db_session.add(session)
    await db_session.flush()

    orchestrator = MdtOrchestrator(
        db_session, agents, provider_bundle=ProviderBundle(provider=provider), institution_id="institution-1"
    )
    session = await orchestrator.run(session)

    assert session.status == "stopped"
    assert session.final_answer["title"].startswith("ESCALATED")
    assert "most_likely" not in session.final_answer


async def test_model_provider_not_configured_refuses_to_run(db_session: AsyncSession):
    from app.core.errors import ModelProviderNotConfigured

    agents = [make_agent("cardiology", "Cardiology")]
    session = make_session()
    db_session.add(session)
    await db_session.flush()

    # No credentials: the bundle reports unconfigured.
    orchestrator = MdtOrchestrator(
        db_session, agents, provider_bundle=ProviderBundle(), institution_id="institution-1"
    )
    try:
        await orchestrator.run(session)
    except ModelProviderNotConfigured:
        pass
    else:  # pragma: no cover - only when a real key is present in the environment
        assert orchestrator.bundle.configured, "Run succeeded, so a provider must be configured."
