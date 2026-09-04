# Security architecture

**Assume the client is compromised.** Everything of value — prompts, orchestration logic,
model credentials, institutional secrets — lives on the server (plan §26).

## What is never in the APK/AAB

- Master prompts and system policies
- API keys, model credentials, institutional master passwords
- Proprietary orchestration logic
- Anything that would let a user override developer-controlled activation state

A regional/institutional "password change" is therefore implemented as **server-side
authorisation**, not as a secret embedded in the package (plan §23, §24):

```
Developer → creates institution → creates authorisation policy
        → user authenticates → server verifies → short-lived access token issued
```

The developer can disable an institution, disable a user, revoke sessions, rotate credentials,
change policies, disable agents, disable features — all effective immediately.

## Layers

| Layer | Controls |
|---|---|
| Client | Encrypted token storage (`EncryptedSharedPreferences`), TLS-only `network_security_config` with optional pinning, root/debug/emulator/tamper detection, R8 obfuscation, no screenshots of results, backups excluded, no dangerous permissions |
| Transport | HTTPS only, no cleartext, short-lived access tokens (30 min) + refresh tokens, revocable sessions, TLS validation by the platform |
| API | Authentication, RBAC, rate limiting (gateway), request validation, audit logging, global/per-institution kill switch |
| Application | Consent gating, feature gating, agent-activation gating, prompt-injection defence, output normalisation, independent safety agent |
| Data | Anonymised research records, no patient-identifiable storage by default, PHI excluded from daily reports and exports |

## Prompt-injection defence (plan §27, §28)

Fixed precedence, enforced in one place (`app/services/prompt_guard.py`):

```
SYSTEM POLICY → ORCHESTRATOR POLICY → AGENT ROLE → PLATFORM MATERIAL → UNTRUSTED USER DATA
```

User-supplied text (question, scenario, pasted documents, PDFs, articles) is escaped, delimited
and placed last. Agents are instructed to record override attempts in `prompt_injection_flags`.
Detected attempts are surfaced to the user and audited.

This is a **defence layer, not a security boundary.** The boundary is architectural: even a fully
compromised client can only call the API with a revocable, short-lived, role-scoped token.

## Identity and access (plan §17, §20, §24)

- Institutional domains are allowlisted per institution; domain checking is a convenience filter,
  the authoritative check is the user record (status, expiry) plus institution status and expiry.
- Roles: `user`, `reviewer`, `developer`, `institution_admin`, `super_admin`.
- Disabling a user or institution revokes all of that principal's active sessions immediately.
- Every privileged action writes an audit entry with actor, action, resource, IP and metadata.

## Kill switch (plan §31)

`PUT /api/v1/config/system-state` with `state=disabled` blocks all access globally or per
institution. Enforcement is server-side, checked on token validation — no client update required.

## Monitoring (plan §29, §30)

- Safety alerts are raised for critical findings, blocked responses, suspected fabrications and
  user-reported unsafe output.
- The developer dashboard reports 🟢 Normal / 🟡 Review required / 🔴 Critical.
- Daily reports contain aggregate metrics only — never raw clinical text.

## Known limitations of this repository state

- Rate limiting, WAF and DDoS protection belong to the deployment gateway and are not implemented
  in the application.
- Play Integrity / App Attest attestation is stubbed client-side; wire server-side verification
  before production.
- Certificate pinning configuration ships commented out (`network_security_config.xml`) — it
  requires your institution's SPKI hashes plus a rotation plan.
- Postgres/Redis are deployment configuration; the default database is SQLite for evaluation only.
- Alembic migrations are not yet generated; `init_db()` creates the schema for development.
