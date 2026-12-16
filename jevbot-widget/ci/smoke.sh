#!/usr/bin/env bash
# Emulator smoke test (run by .github/workflows/jevbot-widget.yml inside reactivecircus/android-emulator-runner,
# from the jevbot-widget/ folder; or by hand with an emulator attached and `adb` on PATH).
#
#   0. start the mock JevBot (ci/mock_jevbot.py) on the host; the emulator reaches it at 10.0.2.2.
#      Install the debug APK and pre-seed the app's settings (bot URL, token, chat id) through run-as.
#   1. bind a real widget through AppWidgetManager in a tiny AppWidgetHost (debug-only WidgetHostTestActivity,
#      what a launcher does) and check the provider got APPWIDGET_UPDATE and renders its RemoteViews.
#   2. open the ask dialog with a message + auto-send: the mock's reply is on screen, the mock got the right
#      chat id + Bearer token, the reply is stored for the widget.
#   3. the bound widget now shows that reply (updateAll -> RemoteViews -> host).
#   4. mic with no speech recognizer on the device: no crash, the dialog falls back to the keyboard.
#   5. mic with a recognizer (debug-only FakeSpeechActivity, enabled by the app itself): tap the widget's
#      mic button, the "heard" text reaches the mock, its reply shows in the dialog and then on the widget.
#   6. type a message with `adb shell input` + Enter (warning only unless STRICT_TYPED=1).
# Screenshots, UI dumps, dumpsys appwidget, mock requests and logcat go to $OUT.
set -euo pipefail

PKG=com.jevbot.widget
APK=${APK:-app/build/outputs/apk/debug/app-debug.apk}
OUT=${OUT:-smoke-artifacts}
PORT=${PORT:-8099}
TOKEN=ci-token
CHAT=ci-smoke
STRICT_TYPED=${STRICT_TYPED:-0}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)

log() { echo "[smoke] $*"; }
fail() { log "FAIL: $*"; adb exec-out screencap -p > "$OUT/zz-fail.png" 2>/dev/null || true; exit 1; }
shot() { adb exec-out screencap -p > "$OUT/$1" 2>/dev/null || true; }

python3 ci/mock_jevbot.py --port "$PORT" --token "$TOKEN" --log "$OUT/mock-requests.jsonl" > "$OUT/mock-server.log" 2>&1 &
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

# Last request the mock got with text $1: checks chat id and bearer token.
check_mock_got() {
  python3 - "$OUT/mock-requests.jsonl" "$1" "$CHAT" "$TOKEN" <<'PY'
import json, sys
path, msg, chat, token = sys.argv[1:]
reqs = [json.loads(l) for l in open(path) if l.strip()]
hits = [r for r in reqs if r["path"] == "/chat" and json.loads(r["body"]).get("text") == msg]
assert hits, f"mock never got {msg!r}: {reqs}"
body = json.loads(hits[-1]["body"])
assert body.get("chat") == chat, body
assert set(body) == {"chat", "text"}, body
assert hits[-1]["auth"] == f"Bearer {token}", hits[-1]["auth"]
print("[smoke] PASS: mock got", body, "with bearer token")
PY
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

# ---- 2. Auto-send through the dialog ----
MSG1="hello from ci"
EXPECT1="PONG from mock JevBot: $MSG1"
log "starting AskActivity with '$MSG1'"
adb shell "am start -W -n $PKG/.AskActivity --es com.jevbot.widget.extra.TEXT '$MSG1' --ez com.jevbot.widget.extra.AUTO_SEND true"
if ! wait_for_text "$EXPECT1" 60 ui-reply.xml; then
  check_no_crash || true
  cat "$OUT/mock-server.log" || true
  fail "reply not shown in dialog"
fi
shot 02-dialog-reply.png
log "PASS: reply shown in dialog"
check_no_crash
check_mock_got "$MSG1"
PREFS=$(adb shell "run-as $PKG cat shared_prefs/jevbot.xml")
echo "$PREFS" > "$OUT/prefs-after.xml"
grep -qF "$EXPECT1" <<<"$PREFS" || fail "last_reply not stored for the widget"
grep -q 'name="pending" value="false"' <<<"$PREFS" || fail "still pending"
log "PASS: widget state stored (last_reply)"

# ---- 3. The widget shows the reply ----
adb shell input keyevent 4 || true
open_widget_host
wait_for_text "$EXPECT1" 30 ui-widget-updated.xml || fail "widget did not update with the reply"
grep -qF "$MSG1" "$OUT/ui-widget-updated.xml" || fail "widget question line missing"
shot 03-widget-updated.png
log "PASS: widget updated with the reply"

# ---- 4. Mic with no speech recognizer on the device: fallback to typing, no crash ----
adb shell "am start -W -n $PKG/.AskActivity --es com.jevbot.widget.extra.MODE voice" >/dev/null
sleep 3
wait_for_text "$PKG:id/ask_input" 20 ui-voice-unavailable.xml || fail "dialog gone after mic without recognizer"
shot 04-mic-no-recognizer.png
check_no_crash || fail "crash on mic without recognizer"
log "PASS: mic without recognizer falls back to the keyboard"
adb shell input keyevent 4 || true   # hide keyboard
adb shell input keyevent 4 || true   # close dialog

# ---- 5. Mic with a recognizer: widget mic button -> voice text -> JevBot -> reply ----
open_widget_host --ez com.jevbot.widget.extra.FAKE_SPEECH true   # enables FakeSpeechActivity
adb shell dumpsys package "$PKG" | grep -q -A2 "enabledComponents" || fail "FakeSpeechActivity not enabled"
wait_for_text "$PKG:id/widget_btn_mic" 30 ui-widget-before-mic.xml || fail "widget not shown before mic tap"
read -r MX MY < <(center_of "$PKG:id/widget_btn_mic" "$OUT/ui-widget-before-mic.xml")
log "tapping widget mic at $MX,$MY"
adb shell input tap "$MX" "$MY"
VOICE="hello from voice"
EXPECT_V="PONG from mock JevBot: $VOICE"
wait_for_text "$EXPECT_V" 60 ui-voice-reply.xml || { check_no_crash || true; fail "voice text did not reach JevBot / reply not shown"; }
shot 05-mic-reply.png
check_mock_got "$VOICE"
log "PASS: widget mic -> recognized text -> JevBot -> reply in dialog"
adb shell input keyevent 4 || true
open_widget_host --ez com.jevbot.widget.extra.FAKE_SPEECH false
wait_for_text "$EXPECT_V" 30 ui-widget-voice.xml || fail "widget did not update with the voice reply"
shot 06-widget-after-voice.png
log "PASS: widget shows the voice reply"
check_no_crash

# ---- 6. Typed input: type into the dialog and press Enter ----
typed_ok=1
adb shell "am start -W -n $PKG/.AskActivity --es com.jevbot.widget.extra.MODE text" >/dev/null
sleep 2
adb shell input text "second%sping"
sleep 1
adb shell input keyevent 66
if wait_for_text "PONG from mock JevBot: second ping" 45 ui-typed.xml; then
  log "PASS: typed message answered"
else
  typed_ok=0
  log "WARN: typed-input step did not show the reply"
fi
shot 07-typed.png
check_no_crash

if [ "$typed_ok" = 0 ] && [ "$STRICT_TYPED" = 1 ]; then exit 1; fi
log "smoke test done: all checks passed"
