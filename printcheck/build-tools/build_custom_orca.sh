#!/bin/bash
# Build OrcaSlicer with the printcheck diagnostics patch (orca-patch/*.patch) from source.
# ~2-3 h on 4 cores the first time. Output: /opt/orca-custom (bin + resources) and orca-custom.tar.gz.
set -euo pipefail
HERE=$(dirname "$(readlink -f "$0")")/..
SRC=${ORCA_SRC:-/opt/orcaslicer-src}
JOBS=${JOBS:-$(nproc)}
if [ ! -d "$SRC/.git" ]; then
  git clone https://github.com/SoftFever/OrcaSlicer "$SRC"
fi
cd "$SRC"
git fetch -q --depth 1 origin "$(cat "$HERE/orca-patch/BASE_COMMIT")" && git checkout -q FETCH_HEAD || true
git apply --check "$HERE"/orca-patch/0001-export-diagnostics.patch 2>/dev/null && git apply "$HERE"/orca-patch/0001-export-diagnostics.patch || echo "patch already applied?"
# Sandboxes that block github.com/*/archive/* downloads: rebuild those archives from git.
python3 "$HERE/build-tools/prefetch_github_archives.py" deps || true
git apply --check "$HERE/build-tools/sandbox-deps-urls.patch" 2>/dev/null && git apply "$HERE/build-tools/sandbox-deps-urls.patch" || true
(yes | ./build_linux.sh -u -r) >/dev/null
./build_linux.sh -d -r -j "$JOBS"
# Configure via the script (it may stop at the unrelated profile_validator link), then build the app only.
./build_linux.sh -s -r -j "$JOBS" || true
cmake --build build --config Release --target OrcaSlicer -- -j"$JOBS"
P=$(mktemp -d)/orca-custom && mkdir -p "$P/bin"
strip -o "$P/bin/orca-slicer" build/src/Release/orca-slicer
cp -a build/src/Release/lib*.so* "$P/bin/" 2>/dev/null || true
cp -a resources "$P/resources"
cat > "$P/orca-slicer.sh" <<'EOS'
#!/bin/bash
D=$(dirname "$(readlink -f "$0")")
export LD_LIBRARY_PATH="$D/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" LC_ALL=C
exec "$D/bin/orca-slicer" "$@"
EOS
chmod +x "$P/orca-slicer.sh"
rm -rf /opt/orca-custom && mv "$P" /opt/orca-custom
tar czf "$HERE/orca-custom.tar.gz" -C /opt/orca-custom .
/opt/orca-custom/orca-slicer.sh --help | grep -q export-diagnostics && echo "OK: diagnostics build at /opt/orca-custom"
