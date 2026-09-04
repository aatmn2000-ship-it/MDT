"""Central configuration.

Security note (plan section 23 / 26):
Nothing in this module is shipped to a client. Secrets are read from the
server environment (or a cloud secret manager in production) and are never
returned by any API response. The Android clients only ever hold short-lived
access tokens.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MDT_", env_file=".env", extra="ignore")

    # ---- Application -----------------------------------------------------
    app_name: str = "MDT Clinical Reasoning Platform"
    environment: Literal["dev", "staging", "prod"] = "dev"
    api_prefix: str = "/api/v1"

    # ---- Database ---------------------------------------------------------
    # SQLite by default so the research MVP runs anywhere; PostgreSQL in
    # deployment: postgresql+asyncpg://user:pass@host:5432/mdt
    database_url: str = "sqlite+aiosqlite:///./mdt_dev.db"
    database_echo: bool = False

    # ---- AuthN / AuthZ ----------------------------------------------------
    jwt_secret: str = Field(default="dev-only-insecure-secret-change-me", min_length=8)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 30          # short-lived (section 23)
    refresh_token_ttl_days: int = 7
    password_hash_iterations: int = 480_000     # PBKDF2-HMAC-SHA256
    allow_local_password_login: bool = True     # set False when OIDC is wired
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_jwks_url: str | None = None

    # ---- Model provider (section 26: server-side only) --------------------
    # "openai" | "anthropic" | "openai_compatible" | "none"
    model_provider: Literal["openai", "anthropic", "openai_compatible", "none"] = "none"
    model_api_key: str | None = None
    model_base_url: str | None = None
    model_name: str = "gpt-4o"
    model_temperature: float = 0.2
    model_max_tokens: int = 4000
    model_timeout_seconds: float = 120.0
    model_max_retries: int = 2

    # ---- Orchestration protocol ------------------------------------------
    max_escalation_rounds: int = 2              # leader-driven extra rounds
    max_discussion_rounds: int = 3
    min_agents_for_session: int = 2
    max_agents_for_session: int = 8
    agent_call_concurrency: int = 8

    # ---- Safety -----------------------------------------------------------
    safety_agent_enabled: bool = True
    block_on_critical_safety: bool = True

    # ---- Evaluation / LMArena (section 15) --------------------------------
    evaluation_layer_enabled: bool = True
    lmarena_enabled: bool = False               # OFF until terms are verified
    lmarena_endpoint: str | None = None
    lmarena_api_key: str | None = None

    # ---- Feature defaults (remote config overrides these per institution) --
    default_feature_medical_question: bool = True
    default_feature_clinical_scenario: bool = False   # Phase 1: OFF (section 38)

    # ---- Data governance ---------------------------------------------------
    store_raw_clinical_text: bool = False       # Phase 1: no patient data at rest
    anonymise_research_records: bool = True

    # ---- Bootstrap ---------------------------------------------------------
    bootstrap_admin_email: str = "admin@institution.example.edu"
    bootstrap_admin_password: str = "change-me-immediately"
    bootstrap_institution_name: str = "Example University Hospital"
    bootstrap_institution_code: str = "EXH-001"
    bootstrap_institution_domain: str = "institution.example.edu"

    # ---- CORS ---------------------------------------------------------------
    cors_origins: list[str] = ["*"]

    @property
    def model_provider_configured(self) -> bool:
        if self.model_provider == "none":
            return False
        return bool(self.model_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
