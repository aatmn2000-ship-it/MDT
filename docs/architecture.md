# Architecture

## System context

```
 Android (user) ─┐
 Android (dev)  ─┼── HTTPS (short-lived bearer token) ──► API Gateway (FastAPI)
 Web console    ─┘                                            │
                                                              ├─ AuthN/AuthZ · consent · RBAC
                                                              ├─ Remote configuration (flags, kill switch)
                                                              ├─ AI Orchestrator
                                                              │     ├─ Specialty agents (R1, R2, escalation)
                                                              │     ├─ Leader agent
                                                              │     ├─ Safety agent (independent)
                                                              │     └─ Uncertainty analyser
                                                              ├─ Evidence / evaluation / LMArena adapter
                                                              ├─ Analytics · audit · research dataset
                                                              └─ Model provider adapters (server-side keys)
                                                                        │
                                                                   Model APIs
```

Clients are thin. They render what the server decides: feature availability, agent activation,
consent requirements, kill-switch state. No prompt, orchestration logic or credential is shipped
to a device (plan §26).

## Backend modules (`backend/app`)

| Module | Responsibility |
|---|---|
| `core/config.py` | Environment-driven settings; no secrets returned by any endpoint |
| `core/db.py` | Async SQLAlchemy engine (SQLite dev / PostgreSQL prod) |
| `core/security.py` | PBKDF2 password hashing, JWT access/refresh tokens, revocable sessions |
| `domain/` | ORM models + enums (identity, configuration, mdt, research, audit) |
| `services/model_provider.py` | OpenAI / OpenAI-compatible / Anthropic / LMArena adapters |
| `services/prompt_registry.py` | Server-side prompt templates with hashed prompt versions |
| `services/prompt_guard.py` | Untrusted-data delimiting, escaping, injection detection |
| `services/agent_registry.py` | Specialty agents defined as YAML data, extensible at runtime |
| `services/orchestrator.py` | The protocol: R1 → R2 → Leader (escalation loop) → Safety → Uncertainty |
| `services/payloads.py` | Normalisation of every model payload into the protocol schema |
| `services/evaluation.py` | Architecture comparison, scoring, anonymised pairwise judging |
| `services/lmarena.py` | Record-only external evaluation adapter (disabled by default) |
| `services/analytics.py` | Daily developer report, safety monitoring |
| `services/research_service.py` | Anonymised research dataset + JSONL export |
| `services/audit_service.py` | Append-only audit log and safety alerts |
| `api/routes/` | HTTP surface: auth, config, agents, mdt, evaluation, analytics, admin, audit, research |

Each module has a single responsibility, typed inputs/outputs, explicit error handling and
audit logging, so an error in one component does not require rethinking the whole system
(plan §42).

## Data model (key tables)

- `institutions`, `users`, `auth_sessions` (revocable), `policy_versions`, `consent_records`
- `feature_flags` (global + per-institution), `agent_configs` (lifecycle), `system_status` (kill switch)
- `mdt_sessions` (public id, status, version manifest, final answer, metrics)
- `agent_messages` (round, kind, payload, model, prompt version, latency, injection flags)
- `leader_decisions`, `safety_reviews`, `feedback`
- `research_records`, `evaluation_cases|runs|results`, `arena_comparisons`, `lmarena_exports`, `daily_reports`
- `audit_logs`, `safety_alerts`

## Failure isolation (plan §43)

- An individual agent error marks that agent `error` and records it in `failed_agents`; the
  remaining agents continue and the Leader is notified.
- The session is only failed when **all** agents fail.
- If a *critical* specialty is missing for the question, the Leader can raise `stop_signal`,
  producing `STOPPED` with an escalation message instead of a conclusion.
- Model-provider failure surfaces as a typed `UpstreamModelError`; missing configuration is a
  typed `ModelProviderNotConfigured` (503) — never a silently degraded clinical answer.

## Adding a specialty

1. Create `backend/app/agents/specialties/<key>.yaml` with focus areas, red flags, versions.
2. `POST /api/v1/agents/sync` (or restart) registers it.
3. Toggle it in the developer console; clients show it as *Available* or *Temporarily unavailable*.

No code change, no client release.

## Deployment targets

See [deployment.md](deployment.md): SQLite for evaluation, PostgreSQL + Redis for production,
Docker images, OpenTelemetry hooks, cloud secret manager for credentials.
