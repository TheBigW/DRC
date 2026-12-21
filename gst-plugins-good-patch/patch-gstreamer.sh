#!/bin/sh

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
WORK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/drc-gstreamer.XXXXXX")

cleanup()
{
  rm -rf -- "$WORK_DIR"
}
trap cleanup EXIT HUP INT TERM

if ! command -v apt-get >/dev/null 2>&1; then
  echo "This script requires an apt-based Linux distribution." >&2
  exit 1
fi

if [ "$(id -u)" -eq 0 ]; then
  SUDO=
else
  SUDO="sudo -A"
fi

run_as_root()
{
  if [ -n "$SUDO" ]; then
    $SUDO "$@"
  else
    "$@"
  fi
}

echo "Installing GStreamer build dependencies..."
run_as_root apt-get update
run_as_root apt-get install -y build-essential dpkg-dev meson ninja-build pkg-config
run_as_root apt-get build-dep -y gstreamer1.0-plugins-good

echo "Downloading and extracting the current gstreamer1.0-plugins-good source..."
(
  cd "$WORK_DIR"
  apt-get source gstreamer1.0-plugins-good
)

AUDIOFX_DIR=$(find "$WORK_DIR" -type f \
  \( -path '*/gst/audiofx/meson.build' -o -path '*/gst/audiofx/Makefile.am' \) \
  -printf '%h\n' 2>/dev/null | head -n 1)

if [ -z "$AUDIOFX_DIR" ]; then
  echo "Could not locate gst/audiofx in the downloaded source package." >&2
  exit 1
fi

SOURCE_DIR=$(dirname "$(dirname "$AUDIOFX_DIR")")
BUILD_DIR="$WORK_DIR/build"

echo "Applying the DRC FIR patch..."
cp "$SCRIPT_DIR/audiofirfilter.c" "$AUDIOFX_DIR/"
cp "$SCRIPT_DIR/audiofirfilter.h" "$AUDIOFX_DIR/"
cp "$SCRIPT_DIR/audiofxbasefirfilter.c" "$AUDIOFX_DIR/"
cp "$SCRIPT_DIR/audiofxbasefirfilter.h" "$AUDIOFX_DIR/"

echo "Configuring GStreamer plugins-good..."
if [ -f "$AUDIOFX_DIR/meson.build" ]; then
  meson setup "$BUILD_DIR" "$SOURCE_DIR" \
    --prefix=/usr/local \
    --buildtype=release \
    -Daudiofx=enabled \
    -Ddoc=disabled \
    -Dtests=disabled \
    -Dexamples=disabled

  echo "Building GStreamer plugins-good..."
  meson compile -C "$BUILD_DIR" gstaudiofx

  PLUGIN_DIR=$(
    meson introspect --installed "$BUILD_DIR" |
    python3 -c 'import json, os, sys
data = json.load(sys.stdin)
for source, destination in data.items():
    if source.endswith("libgstaudiofx.so"):
        print(os.path.dirname(destination))
        break'
  )
  PLUGIN_FILE="$BUILD_DIR/gst/audiofx/libgstaudiofx.so"
else
  (
    cd "$SOURCE_DIR"
    ./configure --prefix=/usr/local
  )

  echo "Building GStreamer plugins-good..."
  make -C "$SOURCE_DIR/gst/audiofx"

  STAGE_DIR="$WORK_DIR/stage"
  run_as_root make -C "$SOURCE_DIR/gst/audiofx" \
    install DESTDIR="$STAGE_DIR"

  PLUGIN_DIR=$(pkg-config --variable=pluginsdir gstreamer-1.0)
  PLUGIN_FILE=$(find "$STAGE_DIR" -type f -name 'libgstaudiofx.so' -print -quit)
fi

if [ -z "$PLUGIN_DIR" ] || [ ! -f "$PLUGIN_FILE" ]; then
  echo "Could not determine the GStreamer plugin file or install directory." >&2
  exit 1
fi

echo "Installing the patched GStreamer plugin..."
run_as_root install -d "$PLUGIN_DIR"
run_as_root install -m 755 \
  "$PLUGIN_FILE" \
  "$PLUGIN_DIR/libgstaudiofx.so"

echo "The patched GStreamer plugin has been installed under $PLUGIN_DIR."
