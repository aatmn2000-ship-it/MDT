"""Version manifest (plan section 33).

Every MDT session stores this manifest so that a stored recommendation can
always be traced back to the exact configuration that produced it.
"""
from __future__ import annotations

from app.services.prompt_registry import get_prompt_registry

APP_VERSION = "0.1.0"
ORCHESTRATOR_VERSION = "1.0"
LEADER_VERSION = "1.0"
SAFETY_AGENT_VERSION = "1.0"
UNCERTAINTY_VERSION = "1.0"
EVIDENCE_DB_VERSION = "0.1-local"
PROTOCOL_VERSION = "1.0"


def version_manifest(agent_versions: dict[str, dict[str, str]] | None = None) -> dict:
    registry = get_prompt_registry()
    return {
        "app_version": APP_VERSION,
        "orchestrator_version": ORCHESTRATOR_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "leader_version": LEADER_VERSION,
        "safety_agent_version": SAFETY_AGENT_VERSION,
        "uncertainty_version": UNCERTAINTY_VERSION,
        "evidence_db_version": EVIDENCE_DB_VERSION,
        "prompt_versions": registry.versions(),
        "agents": agent_versions or {},
    }
