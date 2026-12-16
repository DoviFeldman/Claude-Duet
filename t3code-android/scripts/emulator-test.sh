#!/usr/bin/env bash
# Install + launch an APK on the running (API 28) emulator, screenshot it, scan logcat for crashes.
#
# Usage: emulator-test.sh <apk> <name> [strict|probe]
#   strict (default): exit 1 if install fails, the process dies, or logcat shows a crash.
#   probe:            record everything, never fail (used for the official Play/GitHub APK).
# Writes into $ARTIFACT_DIR/<name>/ and appends a section to $GITHUB_STEP_SUMMARY.
set -uo pipefail

APK="$1"; NAME="$2"; MODE="${3:-strict}"
OUT="${ARTIFACT_DIR:-emulator-artifacts}/$NAME"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
WAIT_SECS="${WAIT_SECS:-90}"
mkdir -p "$OUT"

AAPT=$(ls "$ANDROID_HOME"/build-tools/*/aapt2 2>/dev/null | sort -V | tail -1)
log() { echo "[$NAME] $*"; }
fail() {
  log "FAIL: $*"
  echo "- **FAIL**: $*" >> "$SUMMARY"
  [[ "$MODE" == probe ]] && exit 0 || exit 1
}

echo "### $NAME" >> "$SUMMARY"
adb shell getprop ro.build.version.sdk | tr -d '\r' | sed 's/^/emulator API level: /' | tee "$OUT/device.txt"
adb shell getprop ro.product.cpu.abilist | tr -d '\r' | sed 's/^/emulator ABIs: /' | tee -a "$OUT/device.txt"

if [[ ! -s "$APK" ]]; then fail "APK $APK missing"; fi
"$AAPT" dump badging "$APK" > "$OUT/badging.txt" 2>&1 || true
PKG=$(grep -o "^package: name='[^']*'" "$OUT/badging.txt" | cut -d"'" -f2)
grep -E "^(package|sdkVersion|targetSdkVersion|native-code|uses-feature:|launchable-activity)" "$OUT/badging.txt" | tee "$OUT/badging-summary.txt"
{ echo '```'; cat "$OUT/badging-summary.txt"; echo '```'; } >> "$SUMMARY"
[[ -n "$PKG" ]] || fail "could not read package name from APK"

adb uninstall "$PKG" >/dev/null 2>&1 || true
log "installing $APK ($PKG)"
if ! adb install -r -g "$APK" > "$OUT/install.txt" 2>&1; then
  cat "$OUT/install.txt"
  fail "adb install failed: $(grep -o 'INSTALL_[A-Z_]*\(: .*\)\?' "$OUT/install.txt" | head -1)"
fi
cat "$OUT/install.txt"

adb logcat -c
log "launching"
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 > "$OUT/launch.txt" 2>&1
CRASHED=""
START=$SECONDS
for t in 5 15 30 45 60 75 90 120 150 180; do
  (( t > WAIT_SECS )) && break
  while (( SECONDS - START < t )); do sleep 1; done
  adb exec-out screencap -p > "$OUT/screen-${t}s.png" 2>/dev/null || true
  if ! adb shell pidof "$PKG" >/dev/null 2>&1; then
    log "process not running at ${t}s"
    CRASHED="process died before ${t}s"
    break
  fi
done

adb logcat -d -v threadtime > "$OUT/logcat.txt" 2>&1 || true
adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 && adb pull /sdcard/ui.xml "$OUT/ui.xml" >/dev/null 2>&1 || true
adb shell dumpsys activity activities > "$OUT/activities.txt" 2>&1 || true

# Crash signatures: Java crash, native crash (tombstone), RN red box / fatal JS error, ANR.
grep -nE "FATAL EXCEPTION|AndroidRuntime: |Fatal signal [0-9]+|>>> ${PKG//./\\.} <<<|ANR in ${PKG//./\\.}|ReactNativeJS.*(Fatal|Unhandled|TypeError|ReferenceError)|SoLoader.*(Couldn't|could not)|UnsatisfiedLinkError|NoSuchMethodError|NoClassDefFoundError|ClassNotFoundException" \
  "$OUT/logcat.txt" > "$OUT/crash-lines.txt" || true
grep -nE "ReactNativeJS|ReactNative|unknown:|expo" "$OUT/logcat.txt" | head -400 > "$OUT/logcat-rn.txt" || true

TEXTS=$(grep -o 'text="[^"]\+"' "$OUT/ui.xml" 2>/dev/null | cut -d'"' -f2 | head -40 | paste -sd'|' -)
FOCUS=$(grep -m1 -E "mResumedActivity|ResumedActivity" "$OUT/activities.txt" | tr -s ' ')
log "resumed: $FOCUS"
log "visible texts: $TEXTS"
{
  echo "- resumed activity: \`${FOCUS}\`"
  echo "- visible texts: \`${TEXTS:-<none>}\`"
  echo "- crash-signature lines: $(wc -l < "$OUT/crash-lines.txt")"
  if [[ -s "$OUT/crash-lines.txt" ]]; then echo '```'; head -40 "$OUT/crash-lines.txt"; echo '```'; fi
} >> "$SUMMARY"

if [[ -s "$OUT/crash-lines.txt" ]]; then
  echo "---- crash context ----"
  head -60 "$OUT/crash-lines.txt"
  grep -n -A40 "FATAL EXCEPTION" "$OUT/logcat.txt" | head -120 || true
  grep -n -A30 "Fatal signal" "$OUT/logcat.txt" | head -80 || true
fi

[[ -n "$CRASHED" ]] && fail "$CRASHED"
grep -qE "FATAL EXCEPTION|Fatal signal [0-9]+|ANR in" "$OUT/crash-lines.txt" && fail "crash found in logcat"
[[ "$FOCUS" == *"$PKG"* ]] || fail "app activity is not in the foreground"
[[ -n "$TEXTS" ]] || fail "no text on screen (main screen did not render)"
log "PASS"
echo "- **PASS**: launched, alive after ${WAIT_SECS}s, no crash in logcat" >> "$SUMMARY"
