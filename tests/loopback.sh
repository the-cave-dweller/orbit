#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Build an isolated device with KDE Connect's own TestDaemon and installed plugins.
set -euo pipefail
src="$(realpath "${1:?Pass the kdeconnect-kde source tree matching the installed library}")"
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
lab="$(mktemp -d)"
trap 'rm -rf -- "$lab"' EXIT
test -r "$src/tests/testdaemon.h"
test -x "$(command -v xdotool)"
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
export DBUS_SYSTEM_BUS_ADDRESS="unix:path=$lab/no-system-bus"
export PULSE_SERVER="unix:$lab/no-pulse" QT_FORCE_STDERR_LOGGING=1 LIBGL_ALWAYS_SOFTWARE=1
mesa=/usr/share/glvnd/egl_vendor.d/50_mesa.json
if test -f "$mesa"; then export __EGL_VENDOR_LIBRARY_FILENAMES="$mesa"; fi
sed '/standard_session_servicedirs/d' /usr/share/dbus-1/session.conf > "$lab/bus.conf"
dbus-run-session --config-file="$lab/bus.conf" -- xvfb-run -a -n 310 -s '-screen 0 1344x900x24' bash -euc '
"$HOME/loopback" >"$HOME/log" 2>&1 &
id=$!
cleanup() {
    code=$?
    kill "$id" 2>/dev/null || true
    if ((code)); then cat "$HOME/log"; fi
}
trap cleanup EXIT
for i in {1..100}; do grep -q "LOOPBACK READY 1" "$HOME/log" && break; sleep 0.1; done
grep -q "LOOPBACK READY 1" "$HOME/log"
xdotool search --onlyvisible --pid "$id" --name "^Orbit receiver$" windowfocus
if [[ -n "${ORBIT_TEST_LAN:-}" ]]; then
    python3 -B tests/native_lan.py
else
    python3 -B tests/transfer.py
    python3 -B tests/media.py
fi
'
