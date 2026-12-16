#!/usr/bin/env bash
# T3 Connect sign-in screen: open it from a fresh launch and check that Clerk (clerk.t3.codes)
# initializes and renders its sign-in options. Never types an address or creates an account.
#
# Usage: connect-test.sh <package>
set -uo pipefail
PKG="$1"
OUT="${ARTIFACT_DIR:-emulator-artifacts}/connect"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
mkdir -p "$OUT"
source "$(dirname "$0")/ui-lib.sh"
log() { echo "[connect] $*"; }
dump() {
  adb logcat -d -v threadtime > "$OUT/logcat.txt" 2>/dev/null || true
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 && adb pull /sdcard/ui.xml "$OUT/ui.xml" >/dev/null 2>&1 || true
}
fail() { log "FAIL: $*"; echo "- **T3 Connect FAIL**: $*" >> "$SUMMARY"; adb exec-out screencap -p > "$OUT/screen-final.png"; dump; exit 1; }

adb shell am force-stop "$PKG"
adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
sleep 8
adb exec-out screencap -p > "$OUT/screen-1-launch.png"
log "launch: $(texts)"

# Fresh install with T3 Connect: Welcome has the button. Otherwise the Add environment form has it.
if ! wait_tap "Sign in to T3 Connect" 20; then
  wait_tap "Add environment" 10 || fail "no T3 Connect entry point. Screen: $(texts)"
  sleep 3
  wait_tap "Sign in to T3 Connect" 15 || fail "no 'Sign in to T3 Connect'. Screen: $(texts)"
fi
log "opened sign-in"

T=""
for i in $(seq 1 20); do
  sleep 3
  T=$(texts)
  # Clerk's native AuthView renders these once it has loaded the instance's environment from
  # clerk.t3.codes (social buttons and identifier fields come from the instance config).
  if grep -qiE "Continue with|Email address|Email or|Phone number" <<<"$T"; then break; fi
done
sleep 4
adb exec-out screencap -p > "$OUT/screen-2-signin.png"
T=$(texts)
log "sign-in screen: $T"
dump
grep -nE "Clerk|clerk" "$OUT/logcat.txt" | head -60 > "$OUT/clerk-log.txt" || true
grep -niE "clerk.*(error|exception|fail|invalid|unauthori[sz]ed|forbidden)|(error|exception).*clerk|update.?required" "$OUT/logcat.txt" \
  | grep -v "Rejecting re-init" | head -30 > "$OUT/clerk-errors.txt" || true
cat "$OUT/clerk-log.txt" | head -40
echo "---- clerk errors ----"; cat "$OUT/clerk-errors.txt"

adb shell pidof "$PKG" >/dev/null || fail "app died on the sign-in screen"
grep -qE "FATAL EXCEPTION|Fatal signal [0-9]+" "$OUT/logcat.txt" && fail "crash on the sign-in screen"
grep -qiE "update required|update the app" <<<"$T" && fail "Clerk shows 'update required' for this build. Screen: $T"
grep -qiE "Continue with|Email address|Email or|Phone number" <<<"$T" \
  || fail "Clerk sign-in options did not render. Screen: $T"
echo "- **T3 Connect PASS**: Clerk sign-in rendered: \`${T:0:300}\`" >> "$SUMMARY"
log "PASS"

# Informational (never fails): does upstream's Clerk instance accept this build's OAuth redirect
# (clerk://com.t3tools.t3code.callback)? Tapping "Continue with GitHub" only starts a sign-in
# attempt; Clerk rejects a non-allowlisted redirect_url before sending the browser to GitHub.
# Nothing is typed and no account is created.
# Skip Chrome's first-run screen so the page Clerk opens is visible (emulator images are debuggable).
adb shell 'echo "_ --disable-fre --no-default-browser-check --no-first-run" > /data/local/tmp/chrome-command-line' || true
adb shell am set-debug-app --persistent com.android.chrome >/dev/null 2>&1 || true
adb shell am force-stop com.android.chrome || true
if tap "Continue with GitHub"; then
  sleep 20
  adb exec-out screencap -p > "$OUT/screen-3-oauth.png"
  RES=$(adb shell dumpsys activity activities | grep -m1 mResumedActivity | tr -s ' ')
  OT=$(texts)
  adb logcat -d -v threadtime | grep -iE "ClerkLog|redirect|oauth|START u0.*VIEW|github" | grep -v "Rejecting re-init" | tail -25 > "$OUT/oauth-log.txt"
  log "oauth resumed: $RES"
  log "oauth screen: $OT"
  cat "$OUT/oauth-log.txt"
  echo "- OAuth (GitHub) probe: resumed \`$RES\`, screen \`${OT:0:200}\`" >> "$SUMMARY"
  adb shell input keyevent 4; sleep 2
fi

# Leave the sheet without signing in.
adb shell input keyevent 4; sleep 2
adb shell am force-stop "$PKG"
