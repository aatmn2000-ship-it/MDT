# Mobile apps (Kotlin + Jetpack Compose)

Two modules, four release artifacts (plan §22):

| Module | Package | Artifacts |
|---|---|---|
| `:user` | `com.institution.medmdt.user` | `Medical MDT AI` APK + AAB |
| `:developer` | `com.institution.medmdt.developer` | `MDT Developer` APK + AAB |

## Build

> **Status: builds green in CI.** All four artifacts (user APK/AAB, developer APK/AAB) are
> produced, signature-verified with `apksigner` and uploaded by the release workflow.

The reliable path is CI: **`.github/workflows/android-release.yml`** provisions JDK 17 and the
Android SDK, builds all four artifacts, verifies the signatures and uploads them. Trigger it by
pushing a `v*` tag or via *Actions → Android release artifacts → Run workflow*.

Locally you need JDK 17+ and the Android SDK (platform 35, build-tools 35.0.0):

```bash
./scripts/generate-keystores.sh            # once, creates both keystores
./scripts/build-android.sh                 # all four artifacts, then verifies signatures

# or individually
./gradlew :user:assembleRelease            # user APK
./gradlew :user:bundleRelease              # user AAB
./gradlew :developer:assembleRelease       # developer APK
./gradlew :developer:bundleRelease         # developer AAB
```

The Gradle **wrapper JAR is not committed** (no unverifiable binary in the repo). Both the CI
workflow and `build-android.sh` generate it from the version pinned in
`gradle/wrapper/gradle-wrapper.properties`.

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

Both apps ship **adaptive** launcher icons defined entirely as vector XML — no binary mipmaps, and
valid for every density and mask. `minSdk = 26`, so `mipmap-anydpi-v26` alone is sufficient.

| File | Purpose |
|---|---|
| `res/mipmap-anydpi-v26/ic_launcher.xml` | adaptive icon (background + foreground + monochrome) |
| `res/mipmap-anydpi-v26/ic_launcher_round.xml` | round variant |
| `res/drawable/ic_launcher_foreground.xml` | vector foreground, inside the 66/108dp safe zone |
| `res/values/ic_launcher_colors.xml` | background colour |

The two icons are deliberately distinct — teal medical cross for the user app, dark amber terminal
glyph for the developer console — so they are never confused on a device. Replace them with your
institution's mark as needed. A 512×512 PNG is still required in the **Play Console listing**.

## Signing

Run `./scripts/generate-keystores.sh` to create both (and never commit them):

| File | App |
|---|---|
| `mobile/keystore.user.jks` + `keystore.properties` | user app |
| `mobile/keystore.developer.jks` + `keystore.developer.properties` | developer app |

The apps use **separate** keystores: the developer console can disable the whole platform, so
compromising the user key must not allow shipping a malicious console build.

If a keystore is absent the release build **falls back to the debug key** and prints a warning.
Such a build installs fine for internal testing but **cannot be uploaded to Google Play**; the CI
release job refuses to publish debug-signed artifacts.

For CI, add these repository secrets (the script prints the exact commands):

```
USER_KEYSTORE_BASE64 / USER_KEYSTORE_PASSWORD / USER_KEY_ALIAS
DEVELOPER_KEYSTORE_BASE64 / DEVELOPER_KEYSTORE_PASSWORD / DEVELOPER_KEY_ALIAS
```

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
