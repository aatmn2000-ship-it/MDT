#!/usr/bin/env bash
# Build the four release artifacts (plan section 22):
#   1. User APK   2. User AAB   3. Developer APK   4. Developer AAB
#
# Requires: JDK 17+ and the Android SDK (ANDROID_HOME / ANDROID_SDK_ROOT set),
# with platform 35 and build-tools 35.0.0 installed.
#
# Signing: run scripts/generate-keystores.sh first to create
#   mobile/keystore.properties            (user app)
#   mobile/keystore.developer.properties  (developer app)
# Without them the release builds fall back to the DEBUG key: installable for
# internal testing, but NOT uploadable to Google Play.
#
# CI equivalent: .github/workflows/android-release.yml
set -euo pipefail

cd "$(dirname "$0")/../mobile"

OUT_DIR="${OUT_DIR:-$(pwd)/build/outputs}"
mkdir -p "$OUT_DIR"

# The wrapper JAR is not committed; bootstrap it from a local Gradle if needed.
if [[ ! -f gradlew ]]; then
  if ! command -v gradle >/dev/null 2>&1; then
    echo "ERROR: no ./gradlew and no 'gradle' on PATH to generate it." >&2
    echo "       Install Gradle 8.7+, or run the GitHub Actions workflow instead." >&2
    exit 1
  fi
  GRADLE_VERSION=$(grep -oP 'gradle-\K[0-9.]+(?=-bin\.zip)' gradle/wrapper/gradle-wrapper.properties)
  echo "==> Generating Gradle wrapper ($GRADLE_VERSION)"
  gradle wrapper --gradle-version "$GRADLE_VERSION" --distribution-type bin
fi

VERSION_ARGS=()
[[ -n "${MDT_VERSION_NAME:-}" ]] && VERSION_ARGS+=("-PMDT_VERSION_NAME=$MDT_VERSION_NAME")
[[ -n "${MDT_VERSION_CODE:-}" ]] && VERSION_ARGS+=("-PMDT_VERSION_CODE=$MDT_VERSION_CODE")

echo "==> User APK";       ./gradlew :user:assembleRelease       "${VERSION_ARGS[@]}"
echo "==> User AAB";       ./gradlew :user:bundleRelease         "${VERSION_ARGS[@]}"
echo "==> Developer APK";  ./gradlew :developer:assembleRelease  "${VERSION_ARGS[@]}"
echo "==> Developer AAB";  ./gradlew :developer:bundleRelease    "${VERSION_ARGS[@]}"

echo "==> Collecting artifacts"
cp -v user/build/outputs/apk/release/*.apk         "$OUT_DIR"/ 2>/dev/null || true
cp -v user/build/outputs/bundle/release/*.aab      "$OUT_DIR"/ 2>/dev/null || true
cp -v developer/build/outputs/apk/release/*.apk    "$OUT_DIR"/ 2>/dev/null || true
cp -v developer/build/outputs/bundle/release/*.aab "$OUT_DIR"/ 2>/dev/null || true

# Verify rather than assume: a green build does not mean an uploadable file.
BT="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}/build-tools/35.0.0"
if [[ -x "$BT/apksigner" ]]; then
  echo
  echo "==> Verifying APK signatures"
  for apk in "$OUT_DIR"/*.apk; do
    [[ -f "$apk" ]] || continue
    echo "--- $(basename "$apk") ---"
    "$BT/apksigner" verify --print-certs "$apk" | grep -E "Signer #1 certificate DN|SHA-256" || true
  done
else
  echo "NOTE: apksigner not found at $BT — skipping signature verification."
fi

echo
echo "Artifacts in $OUT_DIR:"
ls -lh "$OUT_DIR"
