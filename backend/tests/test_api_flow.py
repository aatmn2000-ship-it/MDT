"""API-level governance tests: consent, feature flags, agent gating, kill switch."""
from __future__ import annotations

import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.bootstrap import bootstrap
from app.core.config import get_settings
from app.main import app
from app.services import config_service

settings = get_settings()


async def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _login(client: AsyncClient) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": settings.bootstrap_admin_email, "password": settings.bootstrap_admin_password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def bootstrapped(db_session: AsyncSession):
    await bootstrap(db_session)
    await db_session.commit()
    return db_session


async def test_login_and_consent_flow(bootstrapped):
    async with await _client() as client:
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": settings.bootstrap_admin_email, "password": "wrong-password"},
        )
        assert response.status_code == 401

        headers = await _login(client)
        me = (await client.get("/api/v1/auth/me", headers=headers)).json()
        assert me["consent_required"] is True
        assert len(me["outstanding_policies"]) == 6

        accepted = [{"policy_key": p["key"]} for p in me["outstanding_policies"]]
        consent = await client.post(
            "/api/v1/auth/consent", headers=headers, json={"accepted": accepted, "app_version": "0.1.0"}
        )
        assert consent.status_code == 200
        assert consent.json()["consent_required"] is False


async def test_session_blocked_without_consent(bootstrapped):
    async with await _client() as client:
        headers = await _login(client)
        response = await client.post(
            "/api/v1/mdt/sessions",
            headers=headers,
            json={"question": "What is the management of severe aortic stenosis?", "agent_keys": ["cardiology", "nephrology"]},
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "not_authorized"


async def test_feature_flag_gates_the_session_type(bootstrapped):
    async with await _client() as client:
        headers = await _login(client)
        me = (await client.get("/api/v1/auth/me", headers=headers)).json()
        await client.post(
            "/api/v1/auth/consent", headers=headers,
            json={"accepted": [{"policy_key": p["key"]} for p in me["outstanding_policies"]]},
        )

        # Clinical Scenario is OFF by default in Phase 1
        response = await client.post(
            "/api/v1/mdt/sessions",
            headers=headers,
            json={
                "session_type": "clinical_scenario",
                "question": "68-year-old male with chest pain and elevated troponin.",
                "agent_keys": ["cardiology", "nephrology"],
            },
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "feature_disabled"

        # Developer enables it remotely -> immediately available, no new client build
        await client.put(
            "/api/v1/config/flags",
            headers=headers,
            json={"key": config_service.FEATURE_CLINICAL_SCENARIO, "enabled": True},
        )
        config = (await client.get("/api/v1/config", headers=headers)).json()
        assert config["features"]["FEATURE_CLINICAL_SCENARIO"] is True


async def test_disabled_agent_cannot_be_selected(bootstrapped):
    async with await _client() as client:
        headers = await _login(client)
        await client.patch("/api/v1/agents/cardiology", headers=headers, json={"enabled": False})

        agents = (await client.get("/api/v1/agents", headers=headers)).json()
        cardiology = next(a for a in agents["agents"] if a["agent_key"] == "cardiology")
        assert cardiology["selectable"] is False
        assert cardiology["availability_label"] == "Temporarily unavailable"

        response = await client.post(
            "/api/v1/mdt/sessions/preview",
            headers=headers,
            json={"question": "A clinical question about management.", "agent_keys": ["cardiology"]},
        )
        assert response.status_code == 422
        assert response.json()["error"]["details"]["unavailable"][0]["agent_key"] == "cardiology"


async def test_kill_switch_blocks_all_access(bootstrapped):
    async with await _client() as client:
        headers = await _login(client)
        await client.put(
            "/api/v1/config/system-state", headers=headers,
            json={"state": "disabled", "reason": "emergency maintenance"},
        )
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": settings.bootstrap_admin_email, "password": settings.bootstrap_admin_password},
        )
        assert response.status_code == 503

        # Re-enable through a direct service call (all clients are locked out)
        from app.core.db import SessionLocal

        async with SessionLocal() as session:
            await config_service.set_system_state(session, "active", reason="restored")
            await session.commit()

        headers = await _login(client)
        assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 200


async def test_audit_trail_records_governance_changes(bootstrapped):
    async with await _client() as client:
        headers = await _login(client)
        await client.put(
            "/api/v1/config/flags", headers=headers,
            json={"key": config_service.FEATURE_MEDICAL_QUESTION, "enabled": False},
        )
        audit = (await client.get("/api/v1/audit", headers=headers)).json()
        actions = {entry["action"] for entry in audit["entries"]}
        assert "config.flag_updated" in actions
