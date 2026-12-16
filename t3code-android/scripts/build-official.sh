#!/usr/bin/env bash
# Builds the official T3 Code Expo app (apps/mobile in pingdotgg/t3code) as an installable,
# self-contained release APK (JS bundled, signed with Expo's well-known debug keystore).
#
# Expects:
#   T3_SRC        path of a pingdotgg/t3code checkout (pinned commit)
#   PATCH_DIR     directory holding *.patch files to apply on top (git apply, in name order)
#   OUT_DIR       where the APK is copied
#   ABIS          comma-separated ABIs (default: arm64-v8a,x86_64 = Galaxy S10 + emulator)
set -euo pipefail

T3_SRC="$(cd "${T3_SRC:?}" && pwd)"
PATCH_DIR="$(cd "${PATCH_DIR:?}" && pwd)"
OUT_DIR="$(mkdir -p "${OUT_DIR:?}" && cd "$OUT_DIR" && pwd)"
ABIS="${ABIS:-arm64-v8a,x86_64}"

log() { echo "::group::$*"; }
endlog() { echo "::endgroup::"; }

log "Apply patches"
cd "$T3_SRC"
shopt -s nullglob
for p in "$PATCH_DIR"/*.patch; do
  echo "applying $(basename "$p")"
  git apply --verbose "$p"
done
git --no-pager diff --stat
endlog

log "T3 Connect config"
# Upstream's own recipe: `cp .env.example .env` enables T3 Connect against the production
# deployment. Those values (Clerk publishable key, JWT template name, relay URL) are public
# identifiers baked into the official release builds, not secrets. CONNECT=0 builds without.
if [[ "${CONNECT:-1}" == 1 ]]; then
  cp .env.example .env
  grep -E "^(T3CODE_CLERK_PUBLISHABLE_KEY|T3CODE_CLERK_JWT_TEMPLATE|T3CODE_RELAY_URL)=" .env
else
  rm -f .env .env.local
fi
endlog

log "pnpm install"
pnpm install --frozen-lockfile
endlog

cd "$T3_SRC/apps/mobile"
# Production identity (patched package name), no OTA updates from upstream's EAS channel,
export APP_VARIANT=production
export T3CODE_MOBILE_UPDATES_ENABLED=0
export EXPO_NO_GIT_STATUS=1
export EXPO_NO_TELEMETRY=1
export CI=1
export NODE_ENV=production

log "expo config (resolved android section)"
pnpm exec expo config --type public --json | node -e '
  let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const c=JSON.parse(s);
  console.log(JSON.stringify({name:c.name,version:c.version,android:{package:c.android?.package},
    clerk:c.extra?.clerk,relay:c.extra?.relay,
    buildProps:(c.plugins||[]).find(p=>Array.isArray(p)&&p[0]==="expo-build-properties")?.[1]?.android},null,2));});'
endlog

log "expo prebuild"
pnpm exec expo prebuild --platform android --clean --no-install
endlog

cd android
{
  echo "reactNativeArchitectures=${ABIS}"
  echo "org.gradle.jvmargs=-Xmx5g -XX:MaxMetaspaceSize=1g -Dfile.encoding=UTF-8"
  echo "org.gradle.workers.max=$(nproc)"
} >> gradle.properties

log "gradle.properties / minSdk as generated"
cat gradle.properties
grep -rn "minSdk" build.gradle app/build.gradle || true
endlog

log "gradle assembleRelease"
./gradlew --no-daemon --stacktrace assembleRelease -PreactNativeArchitectures="${ABIS}"
endlog

APK=$(ls app/build/outputs/apk/release/*.apk | head -1)
cp "$APK" "$OUT_DIR/t3code-android9.apk"
cp app/build/intermediates/merged_manifests/release/*/AndroidManifest.xml "$OUT_DIR/merged-AndroidManifest.xml" 2>/dev/null \
  || find app/build/intermediates -name AndroidManifest.xml -path "*merged_manifest*release*" -exec cp {} "$OUT_DIR/merged-AndroidManifest.xml" \; -quit || true
ls -la "$OUT_DIR"
