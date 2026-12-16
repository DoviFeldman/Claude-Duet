#!/usr/bin/env bash
# End-to-end pairing on the emulator: the app (already installed and running) adds the T3 Code
# server running on the CI runner (reachable from the emulator as 10.0.2.2) through the normal
# "Add environment" form, exactly as a user would type it.
#
# Usage: pair-test.sh <package> <t3-server-log>
set -uo pipefail
PKG="$1"; T3_LOG="$2"
OUT="${ARTIFACT_DIR:-emulator-artifacts}/pairing"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
mkdir -p "$OUT"
log() { echo "[pairing] $*"; }
fail() { log "FAIL: $*"; echo "- **pairing FAIL**: $*" >> "$SUMMARY"; dump; exit 1; }
dump() {
  adb exec-out screencap -p > "$OUT/screen-final.png" 2>/dev/null || true
  adb logcat -d -v threadtime > "$OUT/logcat.txt" 2>/dev/null || true
  cp "$T3_LOG" "$OUT/t3-server.log" 2>/dev/null || true
}

ui() { adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; adb exec-out cat /sdcard/ui.xml 2>/dev/null | tr '>' '\n'; }
# tap the first node whose text or content-desc equals $1
tap() {
  local line bounds x1 y1 x2 y2
  line=$(ui | grep -E "(text|content-desc)=\"$1\"" | head -1)
  [[ -n "$line" ]] || return 1
  bounds=$(grep -o 'bounds="[^"]*"' <<<"$line" | grep -o '[0-9]\+' | tr '\n' ' ')
  read -r x1 y1 x2 y2 <<<"$bounds"
  adb shell input tap $(((x1 + x2) / 2)) $(((y1 + y2) / 2))
}
wait_tap() { # $1 label, $2 timeout
  local deadline=$((SECONDS + $2))
  while (( SECONDS < deadline )); do tap "$1" && return 0; sleep 2; done
  return 1
}
texts() { ui | grep -oE '(text|content-desc)="[^"]+"' | cut -d'"' -f2 | paste -sd'|' -; }

TOKEN=$(grep -aoE 'token=[A-Za-z0-9_.~-]+' "$T3_LOG" | head -1 | cut -d= -f2)
[[ -n "$TOKEN" ]] || fail "no pairing token in server log"
log "server token found (${#TOKEN} chars)"

adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
sleep 3
wait_tap "Add environment" 30 || fail "no 'Add environment' button. Screen: $(texts)"
sleep 3
adb exec-out screencap -p > "$OUT/screen-1-form.png"
log "form: $(texts)"

wait_tap "Address" 15 || fail "no Address field. Screen: $(texts)"
sleep 1
adb shell input text "10.0.2.2:3773"
tap "Code" || fail "no Code field. Screen: $(texts)"
sleep 1
adb shell input text "$TOKEN"
sleep 1
adb exec-out screencap -p > "$OUT/screen-2-filled.png"
adb shell input keyevent 66 # IME "go" -> submit
log "submitted"

ok=""
for _ in $(seq 1 30); do
  sleep 3
  T=$(texts)
  if ! grep -qE "Add environment|Or enter the address and code|No environments connected" <<<"$T"; then ok=1; break; fi
done
sleep 5
adb exec-out screencap -p > "$OUT/screen-3-after.png"
T=$(texts)
log "after pairing: $T"
dump
grep -iE "pair|auth|session" "$T3_LOG" | tail -20 || true
if ! adb shell pidof "$PKG" >/dev/null; then fail "app process died during pairing"; fi
if grep -qE "FATAL EXCEPTION|Fatal signal [0-9]+" "$OUT/logcat.txt"; then
  grep -n -A30 -E "FATAL EXCEPTION|Fatal signal" "$OUT/logcat.txt" | head -80
  fail "crash during pairing"
fi
[[ -n "$ok" ]] || fail "still on the pairing/empty screen after 90s. Screen: $T"
echo "- **pairing PASS**: added the CI runner's t3 server; screen now: \`${T:0:300}\`" >> "$SUMMARY"
log "PASS"
