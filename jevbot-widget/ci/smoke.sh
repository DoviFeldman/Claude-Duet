#!/usr/bin/env bash
# Emulator smoke test (run by .github/workflows/android.yml inside reactivecircus/android-emulator-runner,
# or by hand with an emulator/device attached and `adb` on PATH):
#   1. start the mock JevBot server on the host (the emulator reaches it at 10.0.2.2)
#   2. install the debug APK, pre-seed the app's settings (bot URL + token) via run-as
#   3. open the ask dialog with a message + auto-send, assert the mock's reply is on screen,
#      in the stored widget state, and that the mock got the right request (chat id, token)
#   4. type a second message with `adb shell input` + Enter (typed-input path)
#   5. screenshots, UI dumps, logcat -> $OUT
set -euo pipefail

PKG=com.jevbot.widget
APK=${APK:-app/build/outputs/apk/debug/app-debug.apk}
OUT=${OUT:-smoke-artifacts}
PORT=${PORT:-8099}
TOKEN=ci-token
CHAT=ci-smoke
STRICT_TYPED=${STRICT_TYPED:-0}   # 1 = fail the job if the typed-input step fails too
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)

log() { echo "[smoke] $*"; }

python3 ci/mock_jevbot.py --port "$PORT" --token "$TOKEN" --log "$OUT/mock-requests.jsonl" > "$OUT/mock-server.log" 2>&1 &
MOCK_PID=$!
cleanup() {
  adb logcat -d > "$OUT/logcat.txt" 2>/dev/null || true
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
adb logcat -c || true

log "installing $APK"
adb install -r -t "$APK"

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
grep -q "10.0.2.2:$PORT" <<<"$SEEDED" || { log "seeding prefs failed: $SEEDED"; exit 1; }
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
  if grep -A 20 "FATAL EXCEPTION" "$OUT/logcat-check.txt" | grep -q "$PKG"; then
    log "app crashed:"; grep -A 30 "FATAL EXCEPTION" "$OUT/logcat-check.txt" | head -60
    return 1
  fi
}

# ---- 1. Auto-send through the dialog ----
MSG1="hello from ci"
EXPECT1="PONG from mock JevBot: $MSG1"
log "starting AskActivity with '$MSG1'"
adb shell "am start -W -n $PKG/.AskActivity --es com.jevbot.widget.extra.TEXT '$MSG1' --ez com.jevbot.widget.extra.AUTO_SEND true"

if wait_for_text "$EXPECT1" 60 ui-reply.xml; then
  log "PASS: reply shown in dialog"
else
  log "FAIL: reply not shown in dialog"
  adb exec-out screencap -p > "$OUT/smoke-fail.png" || true
  check_no_crash || true
  cat "$OUT/mock-server.log" || true
  exit 1
fi
adb exec-out screencap -p > "$OUT/smoke-reply.png"
check_no_crash

# Request the mock received
python3 - "$OUT/mock-requests.jsonl" "$MSG1" "$CHAT" "$TOKEN" <<'PY'
import json, sys
path, msg, chat, token = sys.argv[1:]
reqs = [json.loads(l) for l in open(path) if l.strip()]
hits = [r for r in reqs if r["path"] == "/chat" and json.loads(r["body"]).get("text") == msg]
assert hits, f"mock never got {msg!r}: {reqs}"
body = json.loads(hits[-1]["body"])
assert body.get("chat") == chat, body
assert hits[-1]["auth"] == f"Bearer {token}", hits[-1]["auth"]
print("[smoke] PASS: mock got", body, "with bearer token")
PY

# Stored state that the home-screen widget renders
PREFS=$(adb shell "run-as $PKG cat shared_prefs/jevbot.xml")
echo "$PREFS" > "$OUT/prefs-after.xml"
grep -qF "$EXPECT1" <<<"$PREFS" || { log "FAIL: last_reply not stored for the widget"; exit 1; }
grep -q 'name="pending" value="false"' <<<"$PREFS" || { log "FAIL: still pending"; exit 1; }
log "PASS: widget state stored (last_reply)"

# ---- 2. Typed input: type into the dialog and press Enter ----
typed_ok=1
adb shell "am start -W -n $PKG/.AskActivity --es com.jevbot.widget.extra.MODE text"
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
adb exec-out screencap -p > "$OUT/smoke-typed.png" || true
check_no_crash

if [ "$typed_ok" = 0 ] && [ "$STRICT_TYPED" = 1 ]; then exit 1; fi
log "smoke test done"
