# Mobile apps (Kotlin + Jetpack Compose)

Two modules, four release artifacts (plan §22):

| Module | Package | Artifacts |
|---|---|---|
| `:user` | `com.institution.medmdt.user` | `Medical MDT AI` APK + AAB |
| `:developer` | `com.institution.medmdt.developer` | `MDT Developer` APK + AAB |

> **Not compiled in this environment.** The Android SDK/Java toolchain is not available here, so
> these sources are complete but unbuilt. Open this directory in Android Studio, or run the Gradle
> commands in CI, to produce the APK/AAB files. See [../docs/deployment.md](../docs/deployment.md).

## Build

```bash
./scripts/build-android.sh                 # all four artifacts

# or individually
./gradlew :user:assembleRelease            # user APK
./gradlew :user:bundleRelease              # user AAB
./gradlew :developer:assembleRelease       # developer APK
./gradlew :developer:bundleRelease         # developer AAB
```

## Configuration

`gradle.properties`:

```
INSTITUTION_NAMESPACE=com.institution.medmdt
INSTITUTION_NAME=Example University Hospital
MDT_API_BASE_URL=https://mdt-api.institution.example.edu
```

Change `INSTITUTION_NAMESPACE` and the `namespace` + `applicationId` in each module's
`build.gradle.kts` to re-brand for your institution. The API endpoint can be overridden per
environment with `MDT_API_BASE_URL` in `local.properties`.

## Launcher icons

The manifests reference `@mipmap/ic_launcher` / `@mipmap/ic_launcher_round`. Generate them with
**Android Studio → Resource Manager → Image Asset**, or replace the references with your own
drawable. Binary mipmaps are intentionally not committed here.

## Signing

Create (and never commit):

- `mobile/keystore.properties` → user app
- `mobile/keystore.developer.properties` → developer app

Use **separate** keystores for the two apps and store them in your secret manager.

## User app flow

```
Login → Consent → [Medical Question | Clinical Scenario] → Specialty selection
      → MDT (R1 → R2 → Leader → Safety) → Structured result → Feedback
```

Feature availability and agent activation come from the server on every launch; the client
cannot override them.

## Developer app

Dashboard: system status + emergency disable/restore, feature flags, agents (enable/disable),
safety alerts with acknowledgement, daily report generation, evaluation runs, LMArena adapter
status, audit log. Every action is authorised and audited server-side.

## Client hardening (see [../docs/security.md](../docs/security.md))

- Tokens in `EncryptedSharedPreferences`; no model credentials or prompts on the device
- HTTPS only (`res/xml/network_security_config.xml`), optional certificate pinning with rotation
- Root / emulator / debugger / debuggable-build detection (`security/IntegrityChecks.kt`)
- R8 obfuscation and resource shrinking in release builds
- Backups and cloud transfer excluded for all clinical data domains
- No dangerous permissions requested
