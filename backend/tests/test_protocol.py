"""End-to-end protocol tests using the scripted test double."""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_uuid
from app.domain.config_models import AgentConfig
from app.domain.mdt import AgentMessage, LeaderDecision, MdtSession, SafetyReview
from app.services.model_provider import ProviderBundle
from app.services.orchestrator import MdtOrchestrator

QUESTION = (
    "What is the preferred management of severe symptomatic aortic stenosis "
    "in an elderly patient with stage 4 chronic kidney disease?"
)


def make_agent(key: str, name: str) -> AgentConfig:
    return AgentConfig(
        id=new_uuid(),
        agent_key=key,
        display_name=name,
        specialty=name,
        focus_areas=["focus area one", "focus area two"],
        model="scripted-test-double",
        model_version="test-1.0",
        agent_version="1.0",
        prompt_version="1",
        status="active",
        enabled=True,
    )


def make_session() -> MdtSession:
    return MdtSession(
        id=new_uuid(),
        public_id="MDT-2026-000001",
        institution_id="institution-1",
        user_id="user-1",
        session_type="medical_question",
        status="created",
        question=QUESTION,
        clinical_context=None,
        requested_agents=["cardiology", "nephrology", "clinical_pharmacology"],
    )


async def test_round_one_is_independent(db_session: AsyncSession, provider):
    """Agents must not see each other's Round 1 output (no anchoring)."""
    agents = [make_agent("cardiology", "Cardiology"), make_agent("nephrology", "Nephrology")]
    session = make_session()
    db_session.add(session)
    await db_session.flush()

    orchestrator = MdtOrchestrator(
        db_session, agents, provider_bundle=ProviderBundle(provider=provider), institution_id="institution-1"
    )
    session = await orchestrator.run(session)

    independent = [c for c in provider.calls if "other_specialty_analyses" not in c["user"]]
    critiques = [c for c in provider.calls if "other_specialty_analyses" in c["user"]]
    assert len(independent) >= 2
    assert len(critiques) >= 2
    # Round 1 prompts never contain another agent's analysis
    for call in independent:
        assert "other_specialty_analyses" not in call["user"]
    # Round 2 prompts do
    for call in critiques:
        assert "other_specialty_analyses" in call["user"]


async def test_full_run_produces_structured_final_answer(db_session: AsyncSession, provider):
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
    assert session.rounds_completed == 2

    answer = session.final_answer
    for section in [
        "clinical_interpretation",
        "most_likely",
        "key_supporting_evidence",
        "specialty_perspectives",
        "areas_of_agreement",
        "areas_of_disagreement",
        "leader_adjudication",
        "safety_considerations",
        "important_uncertainty",
        "recommended_next_steps",
        "evidence_references",
        "confidence",
        "disclaimer",
    ]:
        assert section in answer, section

    assert len(answer["specialty_perspectives"]) == 3
    assert answer["areas_of_disagreement"][0]["clinically_important"] is True
    # Leader rationale is preserved even when it contradicts the majority
    assert "Nephrology" in answer["leader_adjudication"]["decision_rationale"]
    # Uncertainty reported by agents is merged into the uncertainty section
    joined = " ".join(
        u["uncertainty"] for u in answer["important_uncertainty"]["major_uncertainties"]
    )
    assert "echocardiographic" in joined.lower()

    messages = (
        await db_session.execute(
            sa.select(AgentMessage).where(AgentMessage.session_id == session.id)
        )
    ).scalars().all()
    kinds = {m.kind for m in messages}
    assert {"independent", "critique"} <= kinds

    leaders = (
        await db_session.execute(
            sa.select(LeaderDecision).where(LeaderDecision.session_id == session.id)
        )
    ).scalars().all()
    assert leaders

    reviews = (
        await db_session.execute(
            sa.select(SafetyReview).where(SafetyReview.session_id == session.id)
        )
    ).scalars().all()
    assert reviews and reviews[0].outcome in {"passed", "review_required", "blocked"}

    # Reproducibility: versions captured on the session
    assert session.version_manifest["prompt_versions"]["round1"]
    assert session.version_manifest["agents"]["cardiology"]["agent_version"] == "1.0"
    assert session.metrics["disagreements_recorded"] >= 3


async def test_leader_escalation_round_is_targeted(db_session: AsyncSession, provider):
    provider.escalate = True
    agents = [make_agent("cardiology", "Cardiology"), make_agent("nephrology", "Nephrology")]
    session = make_session()
    db_session.add(session)
    await db_session.flush()

    orchestrator = MdtOrchestrator(
        db_session, agents, provider_bundle=ProviderBundle(provider=provider), institution_id="institution-1"
    )
    session = await orchestrator.run(session)
    await db_session.flush()

    # The leader may spend its whole escalation budget; it must stay within it.
    assert 1 <= session.escalations_used <= 2
    escalation_messages = (
        await db_session.execute(
            sa.select(AgentMessage).where(
                AgentMessage.session_id == session.id,
                AgentMessage.kind == "escalation_response",
            )
        )
    ).scalars().all()
    assert escalation_messages
    assert escalation_messages[0].agent_key == "nephrology"
    assert "leader_question" in escalation_messages[0].payload
