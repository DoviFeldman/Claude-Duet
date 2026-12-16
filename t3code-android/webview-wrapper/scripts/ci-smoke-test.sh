#!/usr/bin/env bash
# Smoke test run inside reactivecircus/android-emulator-runner (API 28 emulator).
#
# Expects:
#   APK          path to the debug APK
#   T3_LOG       log file of a `t3 serve` started on the runner (contains the pairing URL)
#   ARTIFACT_DIR where screenshots / logs are written
#
# Flow: install app -> setup screen -> type the pairing URL using 10.0.2.2 (the emulator's alias
# for the runner's loopback) -> wait for the WebView to load the T3 Code page -> screenshot.
# Pass criteria: the WebView received the T3 Code HTML (document title contains "T3 Code").
set -euo pipefail

APK="${APK:-app/build/outputs/apk/debug/app-debug.apk}"
T3_LOG="${T3_LOG:-t3.log}"
ARTIFACT_DIR="${ARTIFACT_DIR:-smoke-artifacts}"
PKG="dev.agentview.app"
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"
mkdir -p "$ARTIFACT_DIR"

log() { echo "[smoke] $*"; }

dump_debug() {
  adb exec-out screencap -p > "$ARTIFACT_DIR/final.png" 2>/dev/null || true
  adb logcat -d > "$ARTIFACT_DIR/logcat-full.txt" 2>/dev/null || true
  adb logcat -d -s AgentView:V chromium:V > "$ARTIFACT_DIR/logcat-app.txt" 2>/dev/null || true
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 && adb pull /sdcard/ui.xml "$ARTIFACT_DIR/ui.xml" >/dev/null 2>&1 || true
  cp "$T3_LOG" "$ARTIFACT_DIR/t3-server.log" 2>/dev/null || true
}
trap dump_debug EXIT

wait_for_log() { # $1 = regex, $2 = timeout seconds
  local deadline=$((SECONDS + $2))
  while (( SECONDS < deadline )); do
    if adb logcat -d -s AgentView:V | grep -Eq "$1"; then return 0; fi
    sleep 2
  done
  return 1
}

tap_view_by_id() { # taps the centre of a view found via uiautomator
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || return 1
  local bounds
  bounds=$(adb exec-out cat /sdcard/ui.xml | tr '>' '\n' | grep "resource-id=\"$1\"" | grep -o 'bounds="[^"]*"' | head -1 | grep -o '[0-9]\+' | tr '\n' ' ') || return 1
  read -r x1 y1 x2 y2 <<<"$bounds"
  [[ -n "${y2:-}" ]] || return 1
  adb shell input tap $(((x1 + x2) / 2)) $(((y1 + y2) / 2))
}

log "Waiting for boot to settle"
adb wait-for-device
adb shell settings put global window_animation_scale 0 || true
adb shell settings put global transition_animation_scale 0 || true
adb shell settings put global animator_duration_scale 0 || true
adb shell input keyevent 82 || true # dismiss lock screen if any

log "Installing $APK"
adb install -r -g "$APK"

TOKEN=$(grep -ao 'token=[A-Za-z0-9_-]*' "$T3_LOG" | head -1 | cut -d= -f2 || true)
if [[ -n "$TOKEN" ]]; then
  URL="http://10.0.2.2:3773/pair#token=${TOKEN}"
else
  log "No pairing token found in $T3_LOG; using bare server URL"
  URL="http://10.0.2.2:3773/"
fi
log "Server URL for emulator: ${URL%%#*}"

# Sanity check from inside the emulator's network namespace is not possible with toybox,
# so check from the runner side instead.
curl -fsS -o /dev/null -H 'Host: 10.0.2.2:3773' http://127.0.0.1:3773/ && log "Server answers on the runner"

adb logcat -c
log "Launching app (first launch -> setup screen)"
adb shell am start -W -n "$PKG/.MainActivity"
sleep 4
adb exec-out screencap -p > "$ARTIFACT_DIR/01-setup.png"

# Type the URL into the focused field and submit with Enter (IME action "Go").
adb shell "input text '$URL'"
sleep 1
adb exec-out screencap -p > "$ARTIFACT_DIR/02-setup-filled.png"
adb shell input keyevent 66

if ! wait_for_log 'Loading http' 15; then
  log "Enter did not submit; tapping the Connect button instead"
  adb shell input keyevent 4 || true # hide keyboard
  sleep 1
  tap_view_by_id "$PKG:id/connect" || true
fi

log "Waiting for the T3 Code page"
if ! wait_for_log 'TITLE .*T3 Code|PAGE_FINISHED .*title=.*T3 Code' 120; then
  log "FAIL: T3 Code page title never appeared"
  adb logcat -d -s AgentView:V | tail -50
  echo "### Android smoke test: FAILED (page did not load)" >> "$SUMMARY"
  exit 1
fi
log "T3 Code HTML loaded in the WebView"

# Give the page-check (posted 8 s after onPageFinished) time to report.
wait_for_log 'PAGE_CHECK' 40 || true
sleep 2
adb exec-out screencap -p > "$ARTIFACT_DIR/03-loaded.png"
# Dismiss the "WebView too old" dialog if shown and capture the page itself.
adb shell input keyevent 4 || true
sleep 2
adb exec-out screencap -p > "$ARTIFACT_DIR/04-page.png"

WEBVIEW_LINE=$(adb logcat -d -s AgentView:V | grep -o 'WEBVIEW .*' | tail -1 || true)
CHECK_LINE=$(adb logcat -d -s AgentView:V | grep -o 'PAGE_CHECK .*' | tail -1 || true)
log "$WEBVIEW_LINE"
log "$CHECK_LINE"

{
  echo "### Android smoke test (API 28 emulator): PASSED"
  echo
  echo "- WebView loaded the T3 Code page served by \`t3 serve\` on the runner via 10.0.2.2"
  echo "- \`${WEBVIEW_LINE:-WEBVIEW unknown}\`"
  echo "- \`${CHECK_LINE:-PAGE_CHECK not reported}\`"
  if echo "$CHECK_LINE" | grep -q 'bootShellVisible\\\?":true'; then
    echo "- Note: the JS app did not boot. Stock API 28 emulator images ship an old WebView;"
    echo "  real phones get a current WebView/Chrome from the Play Store (see README)."
  fi
} >> "$SUMMARY"
