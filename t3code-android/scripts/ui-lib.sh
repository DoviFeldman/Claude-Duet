# Shared uiautomator helpers (sourced).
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
wait_tap() { # $1 label regex, $2 timeout
  local deadline=$((SECONDS + $2))
  while (( SECONDS < deadline )); do tap "$1" && return 0; sleep 2; done
  return 1
}
hide_keyboard() { # BACK only while the IME is up, so it never leaves the screen
  if adb shell dumpsys input_method | grep -q "mInputShown=true"; then adb shell input keyevent 4; sleep 2; fi
}
texts() { ui | grep -oE '(text|content-desc)="[^"]+"' | cut -d'"' -f2 | paste -sd'|' -; }
