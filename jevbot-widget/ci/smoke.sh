#!/usr/bin/env bash
# Emulator smoke test (run by .github/workflows/jevbot-widget.yml inside reactivecircus/android-emulator-runner,
# from the jevbot-widget/ folder; or by hand with an emulator attached and `adb` on PATH).
#
#   0. start the mock JevBot (ci/mock_jevbot.py) on the host (the emulator reaches it at 10.0.2.2). Like a
#      Cloudflare Tunnel with Access in front of the real bot, it wants CF-Access-Client-Id/-Secret (and a
#      Bearer token). Install the debug APK and pre-seed the app's settings through run-as.
#   1. bind a real widget through AppWidgetManager in a tiny AppWidgetHost (debug-only WidgetHostTestActivity,
#      what a launcher does): APPWIDGET_UPDATE handled, RemoteViews rendered.
#   2. keyboard button on the widget -> the thin input bar (QuickInputActivity); type + Enter -> the bar closes,
#      the widget shows "Thinking…" then the reply; the mock got chat id, text, token and CF headers.
#   3. mic button, no speech service on the device -> a note on the widget, no screen opens.
#   4. mic button, speech service but no mic permission -> a note on the widget, no screen opens.
#   5. mic button with permission and a speech service (debug-only FakeRecognitionService): VoiceService runs as
#      a foreground service, the widget shows "Listening…", the heard text reaches the mock, the reply shows on
#      the widget, and the whole time the widget host stays the foreground activity (no dialog).
#   6. settings screen: the Cloudflare fields are there and "Test connection" gets through the mock.
# Screenshots, UI dumps, dumpsys output, mock requests and logcat go to $OUT.
set -euo pipefail

PKG=com.jevbot.widget
APK=${APK:-app/build/outputs/apk/debug/app-debug.apk}
OUT=${OUT:-smoke-artifacts}
PORT=${PORT:-8099}
TOKEN=ci-token
CHAT=ci-smoke
CF_ID=ci-client.access
CF_SECRET=ci-client-secret
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)

log() { echo "[smoke] $*"; }
fail() { log "FAIL: $*"; adb logcat -d -s JevBotVoice:I | tail -20 || true; adb exec-out screencap -p > "$OUT/zz-fail.png" 2>/dev/null || true; exit 1; }
shot() { adb exec-out screencap -p > "$OUT/$1" 2>/dev/null || true; }

python3 ci/mock_jevbot.py --port "$PORT" --token "$TOKEN" --cf-id "$CF_ID" --cf-secret "$CF_SECRET" --log "$OUT/mock-requests.jsonl" > "$OUT/mock-server.log" 2>&1 &
MOCK_PID=$!
cleanup() {
  adb logcat -d > "$OUT/logcat.txt" 2>/dev/null || true
  adb shell dumpsys appwidget > "$OUT/dumpsys-appwidget-final.txt" 2>/dev/null || true
  kill "$MOCK_PID" 2>/dev/null || true
}
trap cleanup EXIT

for _ in $(seq 1 20); do
  curl -sf "http://127.0.0.1:$PORT/health" >/dev/null && break
  sleep 0.5
done
curl -sf "http://127.0.0.1:$PORT/health" >/dev/null || { log "mock server did not start"; cat "$OUT/mock-server.log"; exit 1; }
log "mock server up on :$PORT"

adb wait-for-device
until [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = "1" ]; do sleep 2; done
adb shell input keyevent 82 || true            # wake / unlock
adb shell wm dismiss-keyguard || true
adb shell settings put system screen_off_timeout 1800000 || true
adb shell svc power stayon true || true
log "device: $(adb shell getprop ro.build.version.release | tr -d '\r') / API $(adb shell getprop ro.build.version.sdk | tr -d '\r')"

log "installing $APK"
adb install -r -t "$APK"
adb logcat -c || true

# Pre-seed settings (same file/keys as Prefs.kt). The debug APK is debuggable, so run-as works.
cat > "$OUT/jevbot.xml" <<EOF
<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map>
    <string name="bot_url">http://10.0.2.2:$PORT/chat</string>
    <string name="bot_token">$TOKEN</string>
    <string name="chat_id">$CHAT</string>
    <string name="cf_access_client_id">$CF_ID</string>
    <string name="cf_access_client_secret">$CF_SECRET</string>
</map>
EOF
adb push "$OUT/jevbot.xml" /data/local/tmp/jevbot.xml >/dev/null
adb shell chmod 644 /data/local/tmp/jevbot.xml
adb shell "run-as $PKG mkdir -p shared_prefs"
if ! adb shell "run-as $PKG cp /data/local/tmp/jevbot.xml shared_prefs/jevbot.xml"; then
  log "run-as cp failed, trying pipe"
  adb shell "cat /data/local/tmp/jevbot.xml | run-as $PKG sh -c 'cat > shared_prefs/jevbot.xml'"
fi
SEEDED=$(adb shell "run-as $PKG cat shared_prefs/jevbot.xml")
grep -q "10.0.2.2:$PORT" <<<"$SEEDED" || fail "seeding prefs: $SEEDED"
log "settings seeded"

# Dump the UI until it contains $1 (or time out after $2 seconds). Leaves the last dump in $OUT/$3.
wait_for_text() {
  local needle=$1 timeout=$2 dump=$3 waited=0
  while [ "$waited" -lt "$timeout" ]; do
    if adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; then
      adb shell cat /sdcard/ui.xml > "$OUT/$dump" 2>/dev/null || true
      if grep -qF "$needle" "$OUT/$dump"; then return 0; fi
    fi
    sleep 2
    waited=$((waited + 2))
  done
  return 1
}

check_no_crash() {
  # (captured to a file first: with pipefail, `adb logcat | grep -q` can fail on SIGPIPE)
  adb logcat -d > "$OUT/logcat-check.txt" 2>/dev/null || true
  if grep -A 20 -E "FATAL EXCEPTION|ANR in" "$OUT/logcat-check.txt" | grep -q "$PKG"; then
    log "app crashed / ANR:"; grep -A 30 -E "FATAL EXCEPTION|ANR in" "$OUT/logcat-check.txt" | head -60
    return 1
  fi
}

# Center of the node with resource-id $1 in UI dump $2, as "x y".
center_of() {
  python3 - "$1" "$2" <<'PY'
import re, sys, xml.etree.ElementTree as ET
rid, path = sys.argv[1:]
for n in ET.parse(path).iter("node"):
    if n.get("resource-id") == rid:
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", n.get("bounds")))
        print((x1 + x2) // 2, (y1 + y2) // 2)
        break
else:
    sys.exit(f"{rid} not in {path}")
PY
}

# Last request the mock got with text $1: checks chat id, bearer token and Cloudflare Access headers.
check_mock_got() {
  python3 - "$OUT/mock-requests.jsonl" "$1" "$CHAT" "$TOKEN" "$CF_ID" "$CF_SECRET" <<'PY'
import json, sys
path, msg, chat, token, cf_id, cf_secret = sys.argv[1:]
reqs = [json.loads(l) for l in open(path) if l.strip()]
hits = [r for r in reqs if r["path"] == "/chat" and json.loads(r["body"]).get("text") == msg]
assert hits, f"mock never got {msg!r}: {reqs}"
body = json.loads(hits[-1]["body"])
assert body.get("chat") == chat, body
assert set(body) == {"chat", "text"}, body
assert hits[-1]["auth"] == f"Bearer {token}", hits[-1]["auth"]
assert hits[-1]["cf_id"] == cf_id and hits[-1]["cf_secret"] == cf_secret, hits[-1]
print("[smoke] PASS: mock got", body, "with bearer token and CF-Access-Client-Id/-Secret")
PY
}

# The activity in front right now (dumpsys), e.g. "com.jevbot.widget/.WidgetHostTestActivity".
resumed() {
  adb shell dumpsys activity activities | grep -m1 -E "mResumedActivity|ResumedActivity:" | grep -oE "[a-z0-9.]+/[A-Za-z0-9.$]+" | head -1
}
# Fail unless the widget host (the "home screen") is the activity in front: no dialog/popup opened.
assert_widget_in_front() {
  local r; r=$(resumed)
  [ "$r" = "$PKG/.WidgetHostTestActivity" ] || fail "$1: expected the widget host in front, got '$r'"
}
wait_resumed() {  # $1 = activity suffix, $2 = timeout (s)
  local waited=0
  while [ "$waited" -lt "$2" ]; do
    [ "$(resumed)" = "$PKG/$1" ] && return 0
    sleep 1; waited=$((waited + 1))
  done
  return 1
}
tap_widget() {  # $1 = view id in the widget
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1 || true
  adb shell cat /sdcard/ui.xml > "$OUT/ui-before-tap.xml"
  X=""; Y=""
  read -r X Y < <(center_of "$PKG:id/$1" "$OUT/ui-before-tap.xml") || true
  [ -n "$X" ] || fail "$1 not on screen"
  log "tapping widget $1 at $X,$Y"
  adb shell input tap "$X" "$Y"
}

open_widget_host() {   # extra args go to `am start`
  adb shell "am start -W --activity-clear-task -n $PKG/.WidgetHostTestActivity $*" >/dev/null
}

# ---- 1. Add the widget (AppWidgetHost + AppWidgetManager.bindAppWidgetIdIfAllowed) ----
adb shell appwidget grantbind --package "$PKG" --user 0 \
  || adb shell cmd appwidget grantbind --package "$PKG" --user 0 \
  || fail "appwidget grantbind"
open_widget_host
wait_for_text "WIDGET_BOUND" 30 ui-widget-initial.xml || { cat "$OUT/ui-widget-initial.xml" || true; fail "widget not bound"; }
wait_for_text "Tap the keyboard or mic to ask JevBot." 30 ui-widget-initial.xml || fail "widget did not render its RemoteViews"
grep -q "$PKG:id/widget_btn_mic" "$OUT/ui-widget-initial.xml" || fail "widget mic button missing"
grep -q "$PKG:id/widget_btn_text" "$OUT/ui-widget-initial.xml" || fail "widget keyboard button missing"
shot 01-widget-added.png
adb shell dumpsys appwidget > "$OUT/dumpsys-appwidget.txt"
grep -n -A3 -i "jevbot" "$OUT/dumpsys-appwidget.txt" | head -40 || true
grep -q "JevBotWidgetProvider" "$OUT/dumpsys-appwidget.txt" || fail "provider not in dumpsys appwidget"
adb logcat -d -s JevBotWidget:I > "$OUT/logcat-widget.txt" || true
grep -q "onUpdate ids=" "$OUT/logcat-widget.txt" || fail "provider never got APPWIDGET_UPDATE"
log "PASS: widget added, APPWIDGET_UPDATE handled, RemoteViews rendered"
check_no_crash

# ---- 2. Keyboard button -> thin input bar -> reply on the widget ----
MSG1="hello from ci"
EXPECT1="PONG from mock JevBot: $MSG1"
tap_widget widget_btn_text
wait_resumed .QuickInputActivity 15 || fail "input bar did not open (in front: $(resumed))"
wait_for_text "$PKG:id/quick_input" 20 ui-type-bar.xml || fail "input bar not on screen"
grep -q "$PKG:id/widget_reply" "$OUT/ui-type-bar.xml" || log "note: widget not in the UI dump behind the bar (dump shows the top window)"
sleep 1
shot 02-type-bar.png
adb shell input text "hello%sfrom%sci"
sleep 1
shot 03-type-bar-text.png
adb shell input keyevent 66
wait_resumed .WidgetHostTestActivity 15 || fail "input bar did not close on send (in front: $(resumed))"
log "PASS: input bar opened from the widget and closed on send"
if wait_for_text "Thinking…" 6 ui-widget-thinking.xml; then shot 04-widget-thinking.png; log "PASS: widget showed Thinking…"; fi
wait_for_text "$EXPECT1" 60 ui-widget-reply.xml || { check_no_crash || true; cat "$OUT/mock-server.log" || true; fail "typed reply not shown on the widget"; }
grep -qF "$MSG1" "$OUT/ui-widget-reply.xml" || fail "widget question line missing"
shot 05-widget-reply-typed.png
assert_widget_in_front "after typed reply"
check_mock_got "$MSG1"
PREFS=$(adb shell "run-as $PKG cat shared_prefs/jevbot.xml")
echo "$PREFS" > "$OUT/prefs-after-typed.xml"
grep -q 'name="pending" value="false"' <<<"$PREFS" || fail "still pending"
log "PASS: typed message -> JevBot -> reply on the widget"
check_no_crash

# ---- 3. Mic, no speech service on the device: a note on the widget, no screen ----
tap_widget widget_btn_mic
wait_for_text "No speech recognition" 20 ui-mic-no-recognizer.xml || { check_no_crash || true; fail "no 'no speech recognition' note on the widget"; }
assert_widget_in_front "mic without speech service"
shot 06-mic-no-recognizer.png
log "PASS: mic without a speech service -> note on the widget, no dialog"
check_no_crash

# ---- 4. Mic, speech service but no mic permission: a note on the widget, no screen ----
open_widget_host --ez com.jevbot.widget.extra.FAKE_RECOGNIZER true   # enables FakeRecognitionService
adb shell dumpsys package "$PKG" > "$OUT/dumpsys-package.txt"
grep -A3 "enabledComponents" "$OUT/dumpsys-package.txt" || true
grep -A3 "enabledComponents" "$OUT/dumpsys-package.txt" | grep -q FakeRecognitionService || fail "FakeRecognitionService not enabled"
wait_for_text "$PKG:id/widget_btn_mic" 20 ui-widget-before-perm.xml || fail "widget not shown"
tap_widget widget_btn_mic
wait_for_text "Microphone not allowed" 20 ui-mic-no-permission.xml || { check_no_crash || true; fail "no 'microphone not allowed' note"; }
assert_widget_in_front "mic without permission"
shot 07-mic-no-permission.png
log "PASS: mic without permission -> note on the widget, no dialog"

# ---- 5. Mic with permission: foreground service listens, text -> JevBot -> reply on the widget ----
adb shell pm grant "$PKG" android.permission.RECORD_AUDIO
VOICE="hello from voice"
EXPECT_V="PONG from mock JevBot: $VOICE"
tap_widget widget_btn_mic
fgs=0
for _ in $(seq 1 8); do
  adb shell dumpsys activity services "$PKG" > "$OUT/dumpsys-services.txt" 2>/dev/null || true
  if grep -q "VoiceService" "$OUT/dumpsys-services.txt" && grep -q "isForeground=true" "$OUT/dumpsys-services.txt"; then fgs=1; break; fi
  sleep 0.5
done
[ "$fgs" = 1 ] || fail "VoiceService did not run as a foreground service"
log "PASS: VoiceService running as a foreground service"
assert_widget_in_front "while listening"
wait_for_text "Listening" 10 ui-mic-listening.xml && shot 08-mic-listening.png || log "note: missed the Listening… state"
assert_widget_in_front "while listening (2)"
wait_for_text "$EXPECT_V" 60 ui-mic-reply.xml || { check_no_crash || true; fail "voice text did not reach JevBot / reply not on the widget"; }
grep -qF "$VOICE" "$OUT/ui-mic-reply.xml" || fail "heard text not shown as the question"
shot 09-mic-reply.png
assert_widget_in_front "after voice reply"
check_mock_got "$VOICE"
adb logcat -d -s JevBotVoice:I > "$OUT/logcat-voice.txt" || true
cat "$OUT/logcat-voice.txt" | tail -5
sleep 2
adb shell dumpsys activity services "$PKG" > "$OUT/dumpsys-services-after.txt" 2>/dev/null || true
grep -q "VoiceService" "$OUT/dumpsys-services-after.txt" && fail "VoiceService still running after the reply"
log "PASS: widget mic -> speech -> JevBot -> reply on the widget, no dialog, service stopped"
check_no_crash

# ---- 6. Settings screen: Cloudflare fields + Test connection through the mock ----
adb shell "am start -W -n $PKG/.SettingsActivity" >/dev/null
wait_for_text "Cloudflare Access" 20 ui-settings.xml || fail "Cloudflare section missing in settings"
grep -qF "Client secret" "$OUT/ui-settings.xml" || fail "Cloudflare client secret field missing"
grep -qF "$CF_ID" "$OUT/ui-settings.xml" || fail "saved Cloudflare client id not shown"
shot 10-settings.png
adb shell input swipe 540 1500 540 300 300   # the buttons are further down
sleep 1
wait_for_text "$PKG:id/settings_test" 10 ui-settings-bottom.xml || fail "Test connection button not found"
TX=""; TY=""
read -r TX TY < <(center_of "$PKG:id/settings_test" "$OUT/ui-settings-bottom.xml") || true
[ -n "$TX" ] || fail "Test connection button not found"
adb shell input tap "$TX" "$TY"
sleep 2
adb shell input swipe 540 1500 540 300 300
wait_for_text "Connected. JevBot said" 30 ui-settings-test.xml || fail "Test connection failed"
shot 11-settings-test.png
check_mock_got "/help"
log "PASS: Test connection (/help) got through with the Cloudflare headers"
check_no_crash

# ---- 7. Looks: compact 2x1 layout, then dark mode (full, compact, input bar, settings) ----
open_widget_host --es com.jevbot.widget.extra.SIZE compact
wait_for_text "$PKG:id/widget_line" 20 ui-compact.xml || fail "compact layout not used at 2x1"
grep -q "$PKG:id/widget_btn_mic" "$OUT/ui-compact.xml" || fail "compact layout lacks the mic button"
grep -qF "PONG from mock JevBot" "$OUT/ui-compact.xml" || fail "compact layout lacks the last reply"
shot 12-compact-light.png
log "PASS: compact layout at 2x1"

adb shell cmd uimode night yes || adb shell settings put secure ui_night_mode 2 || true
sleep 3
log "night mode: $(adb shell cmd uimode night 2>/dev/null | tr -d '\r')"
open_widget_host
wait_for_text "$PKG:id/widget_reply" 20 ui-dark-full.xml || fail "full widget not shown in dark mode"
shot 13-full-dark.png
open_widget_host --es com.jevbot.widget.extra.SIZE compact
wait_for_text "$PKG:id/widget_line" 20 ui-dark-compact.xml || fail "compact widget not shown in dark mode"
shot 14-compact-dark.png
open_widget_host
wait_for_text "$PKG:id/widget_btn_text" 20 ui-dark-before-type.xml || fail "widget not shown"
tap_widget widget_btn_text
wait_resumed .QuickInputActivity 15 || fail "input bar did not open in dark mode"
sleep 1
adb shell input text "what%sis%sthe%sweather%stomorrow"
sleep 1
shot 15-type-bar-dark.png
adb shell input keyevent 4 || true
adb shell input keyevent 4 || true
adb shell "am start -W --activity-clear-task -n $PKG/.SettingsActivity" >/dev/null
wait_for_text "Cloudflare Access" 20 ui-dark-settings.xml || fail "settings not shown in dark mode"
shot 16-settings-dark.png
adb shell cmd uimode night no || true
check_no_crash
log "PASS: dark mode screens rendered"

log "smoke test done: all checks passed"
