#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Run with: bash tests/volume.sh /path/to/matching/kdeconnect-kde
# This PipeWire daemon has only a null sink. No ALSA, device discovery or session manager.
set -euo pipefail
src="$(realpath "${1:?Pass the kdeconnect-kde source tree matching the installed library}")"
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
lab="$(mktemp -d)"
trap 'rm -rf -- "$lab"' EXIT
test -r "$src/tests/testdaemon.h"
command -v pactl pipewire >/dev/null
echo '#define KDECONNECTCORE_EXPORT' > "$lab/kdeconnectcore_export.h"
c++ -fPIC -std=c++20 -I"$src" -I"$src/core" -I"$lab" -I/usr/include/KF6/KCoreAddons -I/usr/include/KF6/KI18n \
    tests/loopback.cpp $(pkg-config --cflags --libs Qt6Widgets Qt6Network Qt6DBus) \
    -lKF6CoreAddons -l:libkdeconnectcore.so.26 -o "$lab/loopback"
export PYTHONPATH="$root" ORBIT_TEST_ISOLATED=1
export HOME="$lab" XDG_RUNTIME_DIR="$lab/runtime" XDG_CACHE_HOME="$lab/.cache"
export XDG_CONFIG_HOME="$lab/.config" XDG_DATA_HOME="$lab/.local/share" XDG_STATE_HOME="$lab/.local/state"
mkdir -m 700 "$XDG_RUNTIME_DIR"
unset WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS SESSION_MANAGER QT_QPA_PLATFORMTHEME
export GDK_BACKEND=x11 QT_QPA_PLATFORM=xcb XDG_SESSION_TYPE=x11 QT_QUICK_BACKEND=software
export QT_FORCE_STDERR_LOGGING=1 LIBGL_ALWAYS_SOFTWARE=1
mesa=/usr/share/glvnd/egl_vendor.d/50_mesa.json
if test -f "$mesa"; then export __EGL_VENDOR_LIBRARY_FILENAMES="$mesa"; fi
export PIPEWIRE_RUNTIME_DIR="$XDG_RUNTIME_DIR" PIPEWIRE_REMOTE=orbit-test
export PULSE_RUNTIME_PATH="$XDG_RUNTIME_DIR/pulse" PULSE_SERVER="unix:$XDG_RUNTIME_DIR/pulse/native"
export DBUS_SYSTEM_BUS_ADDRESS="unix:path=$lab/no-system-bus"
unset PIPEWIRE_CONFIG_DIR PIPEWIRE_CONFIG_PREFIX PIPEWIRE_CONFIG_NAME PIPEWIRE_PROPS LISTEN_FDS LISTEN_PID
mkdir -m 700 "$PULSE_RUNTIME_PATH"
cat > "$lab/orbit.conf" <<'CONF'
context.properties = {
    core.daemon = true
    core.name = orbit-test
    support.dbus = false
}
context.spa-libs = {
    audio.convert.* = audioconvert/libspa-audioconvert
    support.* = support/libspa-support
}
context.modules = [
    { name = libpipewire-module-protocol-native }
    { name = libpipewire-module-metadata }
    { name = libpipewire-module-spa-node-factory }
    { name = libpipewire-module-client-node }
    { name = libpipewire-module-access }
    { name = libpipewire-module-adapter }
    { name = libpipewire-module-protocol-pulse }
]
pulse.properties = { server.address = [ "unix:native" ] }
context.objects = [
    { factory = adapter
      args = {
        factory.name = support.null-audio-sink
        node.name = orbit_silent
        node.description = OrbitSilent
        media.class = "Audio/Sink"
        audio.position = "FL,FR"
        adapter.auto-port-config = { mode = dsp monitor = false position = preserve }
      }
    }
]
CONF
sed '/standard_session_servicedirs/d' /usr/share/dbus-1/session.conf > "$lab/bus.conf"
dbus-run-session --config-file="$lab/bus.conf" -- xvfb-run -a -n 410 -s '-screen 0 1344x900x24' bash -euc '
pipewire -c "$HOME/orbit.conf" >"$HOME/pw.log" 2>&1 &
pw=$!
cleanup() {
    code=$?
    if [[ -n "${id:-}" ]]; then
        kill "$id" 2>/dev/null || true
        wait "$id" 2>/dev/null || true
    fi
    kill "$pw" 2>/dev/null || true
    wait "$pw" 2>/dev/null || true
    if ((code)); then cat "$HOME/pw.log" "$HOME/log" 2>/dev/null || true; fi
}
trap cleanup EXIT
for i in {1..60}; do test -S "$PULSE_RUNTIME_PATH/native" && break; sleep 0.05; done
test -S "$PULSE_RUNTIME_PATH/native"
timeout 5 pactl --server="$PULSE_SERVER" list short sinks
"$HOME/loopback" >"$HOME/log" 2>&1 &
id=$!
for i in {1..100}; do grep -q "LOOPBACK READY 1" "$HOME/log" && break; sleep 0.1; done
grep -q "LOOPBACK READY 1" "$HOME/log"
if [[ -n "${ORBIT_TEST_LAN:-}" ]]; then
    python3 -B tests/native_lan.py
else
    python3 -B tests/volume.py
fi
'
