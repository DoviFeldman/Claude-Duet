#!/bin/bash
# One-shot setup of the printcheck harness on Ubuntu 24.04 (cloud session or local).
# Installs: runtime libs, Python deps, stock OrcaSlicer (AppImage, extracted), OrcaSlicer profiles,
# and the diagnostics-enabled OrcaSlicer build if a prebuilt tarball is available.
set -euo pipefail
HERE=$(dirname "$(readlink -f "$0")")
ORCA_TAG=${ORCA_TAG:-v2.5.4}
BIN_REPO=${PRINTCHECK_BIN_REPO:-https://github.com/DoviFeldman/claude-duet}
BIN_BRANCH=${PRINTCHECK_BIN_BRANCH:-printcheck-bin}

export DEBIAN_FRONTEND=noninteractive
if ! dpkg -s libopengl0 >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq libopengl0 libgl1 libegl1 libglu1-mesa libgtk-3-0t64 libwebkit2gtk-4.1-0 \
      libgstreamer1.0-0 libgstreamer-plugins-base1.0-0 libgstreamer-gl1.0-0 libsecret-1-0 openscad git curl >/dev/null
fi
python3 -m pip install -q trimesh numpy manifold3d rtree scipy networkx shapely matplotlib scikit-image 2>&1 | grep -v WARNING || true

# Stock OrcaSlicer: always installed, used as fallback.
if [ ! -x /opt/orca-stock/AppRun ]; then
  mkdir -p /opt/orca-stock-dl && cd /opt/orca-stock-dl
  V=${ORCA_TAG#v}
  curl -fsSL -o orca.AppImage "https://github.com/SoftFever/OrcaSlicer/releases/download/${ORCA_TAG}/OrcaSlicer_Linux_AppImage_Ubuntu2404_V${V}.AppImage"
  chmod +x orca.AppImage && ./orca.AppImage --appimage-extract >/dev/null
  rm -rf /opt/orca-stock && mv squashfs-root /opt/orca-stock && cd "$HERE" && rm -rf /opt/orca-stock-dl
fi

# Profiles (plain JSON presets; the AppImage only ships packed ones).
if [ ! -d /opt/orca-profiles/resources/profiles ]; then
  git clone -q --depth 1 --filter=blob:none --sparse https://github.com/SoftFever/OrcaSlicer /opt/orca-profiles
  git -C /opt/orca-profiles sparse-checkout set resources/profiles
fi

# Diagnostics-enabled OrcaSlicer (built by build-tools/build_custom_orca.sh), stored split on a branch.
if [ ! -x /opt/orca-custom/orca-slicer.sh ]; then
  T=$(mktemp -d)
  if git clone -q --depth 1 --branch "$BIN_BRANCH" "$BIN_REPO" "$T/bin" \
     && cat "$T"/bin/orca-custom.tar.gz.part* > "$T/orca-custom.tar.gz" \
     && (cd "$T/bin" && sha256sum -c SHA256SUMS >/dev/null); then
    mkdir -p /opt/orca-custom && tar xzf "$T/orca-custom.tar.gz" -C /opt/orca-custom
  else
    echo "diagnostics build not available; printcheck will use stock OrcaSlicer"
  fi
  rm -rf "$T"
fi
echo "printcheck ready: $HERE/printcheck.sh MODEL.stl"
