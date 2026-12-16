#!/usr/bin/env bash
# Emulator smoke test (run by .github/workflows/android.yml inside android-emulator-runner):
#   install APK -> launch MainActivity -> inject GPS fix with `adb emu geo fix`
#   -> assert the native GPS chip shows the coordinates -> save screenshot/logs.
set -uo pipefail

APK="${APK:-android/app/build/outputs/apk/debug/app-debug.apk}"
PKG="app.gpsmaps"
OUT="${OUT:-smoke-artifacts}"
# Values exactly representable in NMEA minutes, so the emulator reports them unchanged.
LAT="37.50000"
LON="-122.25000"
EXPECT="${LAT}, ${LON}"

mkdir -p "$OUT"
adb wait-for-device
# shellcheck disable=SC2016  # expanded on the device
adb shell 'while [ "$(getprop sys.boot_completed)" != "1" ]; do sleep 1; done'

echo "== enabling GPS provider"
adb shell settings put secure location_providers_allowed +gps || true
adb shell settings get secure location_providers_allowed || true

echo "== installing $APK (granting runtime permissions)"
adb install -r -g "$APK" || { echo "install failed"; exit 1; }
adb shell pm grant "$PKG" android.permission.ACCESS_FINE_LOCATION || true

adb logcat -c
echo "== launching"
adb shell am start -W -n "$PKG/.MainActivity"
sleep 5

found=0
for i in $(seq 1 30); do
  # geo fix <longitude> <latitude> [<altitude> [<satellites>]]
  adb emu geo fix "$LON" "$LAT" 15 8 >/dev/null
  sleep 2
  if adb shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; then
    if adb shell cat /sdcard/ui.xml | grep -q "$EXPECT"; then
      found=1
      echo "== attempt $i: UI shows '$EXPECT'"
      break
    fi
  fi
  echo "   attempt $i: not shown yet"
done

sleep 2
adb exec-out screencap -p > "$OUT/screenshot.png" || true
adb shell cat /sdcard/ui.xml > "$OUT/ui-dump.xml" 2>/dev/null || true
adb logcat -d > "$OUT/logcat.txt" || true
grep -E "GpsMaps|GpsTracker|chip:|AndroidRuntime" "$OUT/logcat.txt" | tail -40 || true

if [ "$found" = 1 ]; then
  echo "SMOKE TEST PASSED"
  exit 0
fi
# uiautomator can fail to reach an idle state while the WebView renders; the chip text
# is also logged right after it is set, so accept that as a fallback.
if grep -q "chip: $EXPECT" "$OUT/logcat.txt"; then
  echo "SMOKE TEST PASSED (verified via logcat; uiautomator dump did not contain the text)"
  exit 0
fi
if grep -q "FATAL EXCEPTION" "$OUT/logcat.txt"; then
  echo "App crashed:"; grep -A 20 "FATAL EXCEPTION" "$OUT/logcat.txt" | head -40
fi
echo "SMOKE TEST FAILED: '$EXPECT' not shown"
exit 1
