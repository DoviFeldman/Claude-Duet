#!/usr/bin/env bash
# Prints screenshots as base64 JPEG between markers in the job log, so they can be
# inspected from environments that can read job logs but not download artifacts.
#   bash log-images.sh DIR...
for dir in "$@"; do
  for f in "$dir"/*.png; do
    [ -f "$f" ] || continue
    tmp="$(mktemp --suffix=.jpg)"
    if command -v convert >/dev/null; then convert "$f" -resize '900x900>' -quality 72 "$tmp"; else cp "$f" "$tmp"; fi
    echo "IMG-BEGIN $(basename "$dir")-$(basename "$f")"
    base64 -w 0 "$tmp" | fold -w 6000
    echo
    echo "IMG-END $(basename "$dir")-$(basename "$f")"
    rm -f "$tmp"
  done
done
