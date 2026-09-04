#!/usr/bin/env bash
# Build the four release artifacts (plan section 22):
#   1. Developer APK   2. Developer AAB   3. User APK   4. User AAB
#
# Requires: Android SDK + JDK 17 (Android Studio or CI image).
# Signing:  create mobile/keystore.properties and mobile/keystore.developer.properties
#           (never commit them; keep them in your secret manager).
set -euo pipefail

cd "$(dirname "$0")/../mobile"

OUT_DIR="${OUT_DIR:-$(pwd)/build/outputs}"
mkdir -p "$OUT_DIR"

echo "==> User APK"
./gradlew :user:assembleRelease
echo "==> User AAB"
./gradlew :user:bundleRelease
echo "==> Developer APK"
./gradlew :developer:assembleRelease
echo "==> Developer AAB"
./gradlew :developer:bundleRelease

echo "==> Collecting artifacts"
cp -v user/build/outputs/apk/release/*.apk        "$OUT_DIR"/ 2>/dev/null || true
cp -v user/build/outputs/bundle/release/*.aab     "$OUT_DIR"/ 2>/dev/null || true
cp -v developer/build/outputs/apk/release/*.apk   "$OUT_DIR"/ 2>/dev/null || true
cp -v developer/build/outputs/bundle/release/*.aab "$OUT_DIR"/ 2>/dev/null || true

echo
echo "Artifacts in $OUT_DIR:"
ls -lh "$OUT_DIR"
