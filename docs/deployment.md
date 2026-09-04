# Deployment

## 1. Runtime environment variables

All configuration is server-side. Every variable is prefixed `MDT_`.

### Core

| Variable | Default | Notes |
|---|---|---|
| `MDT_ENVIRONMENT` | `dev` | `dev` \| `staging` \| `prod` |
| `MDT_DATABASE_URL` | `sqlite+aiosqlite:///./mdt_dev.db` | Use `postgresql+asyncpg://…` in production (requires `asyncpg`) |
| `MDT_JWT_SECRET` | dev-only value | **Must** be set in production (≥32 random bytes, from your secret manager) |
| `MDT_ACCESS_TOKEN_TTL_MINUTES` | `30` | Short-lived by design |
| `MDT_CORS_ORIGINS` | `["*"]` | Restrict to your console/client origins |

### Model provider (no credential ⇒ the platform refuses to run sessions)

| Variable | Example |
|---|---|
| `MDT_MODEL_PROVIDER` | `openai` \| `anthropic` \| `openai_compatible` \| `lmarena` \| `none` |
| `MDT_MODEL_API_KEY` | from secret manager — never committed |
| `MDT_MODEL_BASE_URL` | required for `openai_compatible` and `lmarena` |
| `MDT_MODEL_NAME` | `gpt-4o`, `claude-sonnet-4`, … |
| `MDT_MODEL_TEMPERATURE` / `MDT_MODEL_MAX_TOKENS` / `MDT_MODEL_TIMEOUT_SECONDS` | tuning |

### Protocol

| Variable | Default | Notes |
|---|---|---|
| `MDT_MAX_ESCALATION_ROUNDS` | `2` | Leader-driven targeted rounds |
| `MDT_MIN_AGENTS_FOR_SESSION` / `MDT_MAX_AGENTS_FOR_SESSION` | `2` / `8` | |
| `MDT_AGENT_CALL_CONCURRENCY` | `8` | Parallel Round 1/2 calls |
| `MDT_SAFETY_AGENT_ENABLED` | `true` | |
| `MDT_BLOCK_ON_CRITICAL_SAFETY` | `true` | Block finalisation on critical findings |

### Features & governance

| Variable | Default |
|---|---|
| `MDT_DEFAULT_FEATURE_CLINICAL_SCENARIO` | `false` (Phase 1) |
| `MDT_EVALUATION_LAYER_ENABLED` | `true` |
| `MDT_LMARENA_ENABLED` | `false` — see [lmarena-integration.md](lmarena-integration.md) |
| `MDT_STORE_RAW_CLINICAL_TEXT` | `false` (no patient data at rest) |
| `MDT_BOOTSTRAP_ADMIN_EMAIL` / `MDT_BOOTSTRAP_ADMIN_PASSWORD` | change before first boot |

## 2. Run with Docker

```bash
docker compose up --build          # API on :8000, console at /console/index.html
```

`docker-compose.yml` ships with a PostgreSQL service; switch `MDT_DATABASE_URL` accordingly and
add `asyncpg` to `backend/requirements.txt`.

## 3. Production checklist

- [ ] PostgreSQL (managed), automated backups, encryption at rest
- [ ] Secrets in a cloud secret manager, rotated; `MDT_JWT_SECRET` unique per environment
- [ ] Alembic migrations replacing `init_db()` for schema changes
- [ ] Redis for rate limiting / caching at the gateway
- [ ] TLS termination + HSTS; certificate pinning in the apps with a rotation plan
- [ ] Play Integrity / App Attest verification server-side
- [ ] Centralised logging + OpenTelemetry traces; alerting on critical safety alerts
- [ ] Institutional governance sign-off before enabling `FEATURE_CLINICAL_SCENARIO`
- [ ] DPIA / ethics approval before any patient-identifiable data is processed

## 4. Android release artifacts (plan §22)

Four artifacts from two modules:

```bash
cd mobile
./gradlew :user:assembleRelease      # Medical MDT AI        → user APK
./gradlew :user:bundleRelease        # Medical MDT AI        → user AAB
./gradlew :developer:assembleRelease # MDT Developer         → developer APK
./gradlew :developer:bundleRelease   # MDT Developer         → developer AAB
```

Or build all four:

```bash
./scripts/build-android.sh
```

Package identifiers (configurable via `INSTITUTION_NAMESPACE` in `gradle.properties` and the
`namespace`/`applicationId` in each module):

- `com.institution.medmdt.user`
- `com.institution.medmdt.developer`

Signing: create `mobile/keystore.properties` and `mobile/keystore.developer.properties` (never
committed) pointing at **separate** release keystores. Protect them in your secret manager; a
lost user-app keystore means you cannot ship updates under the same package id.

```
# mobile/keystore.properties
storeFile=/secure/path/mdt-user.jks
storePassword=...
keyAlias=mdt-user
keyPassword=...
```

> The Android SDK is not available in the environment where this repository was generated, so the
> modules are **source-complete but not compiled or signed here**. Open `mobile/` in Android
> Studio (or run the Gradle commands above in CI) to produce the four artifacts.
