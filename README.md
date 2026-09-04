# MDT — Multidisciplinary Medical AI Platform

> **Status: Research MVP (Phase 1).** This is AI-assisted clinical decision support and
> research software. It is **not** an autonomous diagnostic device and its output must be
> verified by a qualified clinician.

A controlled, multidisciplinary, multi-agent clinical reasoning framework: specialty agents
reason **independently**, critique each other through a **structured disagreement protocol**,
a **Leader agent** adjudicates (it is not a vote counter), and an **independent Safety agent**
can block finalisation. Every session is versioned, audited and reproducible.

The research value is not the number of agents — it is the **protocol** governing how
independent clinical perspectives interact, challenge one another, resolve disagreement,
quantify uncertainty and prevent unsafe consensus.

---

## Repository layout (plan §42)

```
/backend      FastAPI orchestrator: agents, leader, safety, evidence, evaluation,
              analytics, audit, configuration, authentication, institutions
/web/console  Zero-build web console (user flow + developer dashboard), served by the API
/mobile       Kotlin / Jetpack Compose sources for BOTH apps
              /user        Medical MDT AI        → com.institution.medmdt.user
              /developer   MDT Developer Console → com.institution.medmdt.developer
/docs         Architecture, protocol, security, LMArena, deployment, roadmap
```

## Quickstart

```bash
# 1. Backend + console (SQLite, zero external services)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 2. Configure the SERVER-SIDE model provider (never the client).
#    Supported: openai | anthropic | openai_compatible | lmarena
export MDT_MODEL_PROVIDER=openai
export MDT_MODEL_API_KEY=sk-...
export MDT_MODEL_NAME=gpt-4o

# 3. Run
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000/console/index.html> and sign in with the bootstrap account:

| Email | Password |
|---|---|
| `admin@institution.example.edu` | `change-me-immediately` |

Change it immediately (or set `MDT_BOOTSTRAP_ADMIN_PASSWORD` before first boot).
`GET /api/v1/health/config` reports exactly what is configured — it never returns secrets.

Without a model credential the platform runs but **refuses to produce clinical output**
(`503 model_provider_not_configured`). That is deliberate: it will not silently degrade a
clinical answer.

```bash
cd backend && .venv/bin/pytest -q     # 30 tests, no credentials required
```

## The protocol

```
Round 1  independent analyses ── agents cannot see each other (no anchoring)
Round 2  structured critique ──── forced AGREEMENT/DISAGREEMENT/REASON/SIGNIFICANCE
Leader   adjudication ─────────── preserves minority opinions, may escalate
         ↳ targeted questions to named agents (budget: 2 rounds)
Safety   independent review ───── can BLOCK finalisation → Leader must reassess
Final    structured answer ────── uncertainty, evidence levels, red flags, versions
```

Failure isolation: a failing agent degrades the session and notifies the Leader; the Leader
decides whether the missing specialty is critical and can **stop and escalate to a human**
rather than issuing a conclusion.

See **[docs/protocol.md](docs/protocol.md)** for the full specification.

## Governance built in

| Requirement | Implementation |
|---|---|
| Feature flags without a new APK | Server-side `FeatureFlag` (global + per-institution), resolved on every request |
| Clinical Scenario OFF in Phase 1 | `FEATURE_CLINICAL_SCENARIO=false` by default |
| Extensible specialty list | Drop a YAML file in `backend/app/agents/specialties/` |
| Developer-controlled agent availability | `AgentConfig.enabled/status`; clients cannot override |
| Institutional login | Domain allowlist + server-enforced status, expiry, RBAC |
| Consent | Versioned policies; re-acceptance required on material change |
| Kill switch | Global/per-institution `SystemStatus` checked on every request |
| Password/region-wide control | Server-side authorisation, short-lived tokens, remote session revocation — **no master password in the APK** |
| Prompt-injection defence | Untrusted data delimited, escaped and placed last; layered system → orchestrator → role → data |
| Reproducibility | `MDT-2026-000001` IDs + full version manifest (app, agent, model, prompt, safety) |
| Research dataset | Anonymised `ResearchRecord` + JSONL export; patient data excluded by default |

## LMArena

LMArena is integrated as an **external evaluation/benchmark layer**, never as a dependency of
the clinical decision path. Verification (2026-09-04): lmarena.ai does **not** publish a
general-purpose public inference API, so the adapter ships **disabled** and records anonymised
payloads locally until the operator has confirmed current terms.
Details: **[docs/lmarena-integration.md](docs/lmarena-integration.md)**.

## Research question (plan §37)

> Does structured multidisciplinary multi-agent reasoning (specialty agents + adversarial
> cross-review + leader adjudication + independent safety review) improve clinical
> decision-support **accuracy and safety** compared with single-agent AI?

`POST /api/v1/evaluation/runs` compares four architectures on the same case set:

`single_agent` → `multi_independent` → `specialists_leader` → `specialists_leader_safety`

scored on reference coverage, critical-safety coverage, disagreement detection, latency,
tokens and cost, with an optional anonymised pairwise "arena" judge.

## Documentation

- [docs/architecture.md](docs/architecture.md) — system design and module boundaries
- [docs/protocol.md](docs/protocol.md) — the interaction protocol, schemas, safety rules
- [docs/security.md](docs/security.md) — threat model, client hardening, what is *not* in the APK
- [docs/deployment.md](docs/deployment.md) — environment, PostgreSQL, Docker, signing, 4 release artifacts
- [docs/lmarena-integration.md](docs/lmarena-integration.md) — verification and integration notes
- [docs/roadmap.md](docs/roadmap.md) — Phase 1 / 2 / 3
- [mobile/README.md](mobile/README.md) — Android build instructions

## Disclaimer

AI-assisted clinical decision support and research software. Output does not replace clinical
assessment, local protocols, specialist consultation, or professional judgement. Do not delay
emergency management for an AI discussion.
