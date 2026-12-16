#!/usr/bin/env bash
# Runs inside reactivecircus/android-emulator-runner (API 28). Probes the official APK first
# (never fails the job), then strictly tests the patched build.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
adb wait-for-device
adb shell input keyevent 82 || true
for k in window_animation_scale transition_animation_scale animator_duration_scale; do
  adb shell settings put global $k 0 || true
done
if [[ -n "${OFFICIAL_APK:-}" && -s "${OFFICIAL_APK}" ]]; then
  WAIT_SECS=45 bash "$here/emulator-test.sh" "$OFFICIAL_APK" official-upstream-apk probe
  adb uninstall com.t3tools.t3code >/dev/null 2>&1 || true
fi
bash "$here/emulator-test.sh" "$PATCHED_APK" patched-android9 strict
rc=$?
[[ $rc -eq 0 ]] || exit $rc
if [[ -n "${T3_LOG:-}" && -s "${T3_LOG}" ]]; then
  if ! bash "$here/pair-test.sh" com.t3tools.t3code.android9 "$T3_LOG"; then
    [[ "${PAIRING_STRICT:-0}" == 1 ]] && exit 1
    echo "pairing test failed (non-fatal: PAIRING_STRICT != 1)"
  fi
fi
