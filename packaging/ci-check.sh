#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Exercise the installed package, including the controls in its actual UI.
set -eu
case "${1:-}" in
    qt)  other=gtk; asset=Orbit.qml; excluded=gtk.css ;;
    gtk) other=qt; asset=gtk.css; excluded=Orbit.qml ;;
    *) exit 2 ;;
esac
ui=$1
src=$(cd "$(dirname "$0")/.." && pwd)
prefix=${PREFIX:-/usr}
lib=$prefix/share/orbit-link
desktop=$prefix/share/applications/io.github.the_cave_dweller.Orbit.desktop
test -f "$lib/orbit/$ui.py"
test -f "$lib/orbit/$asset"
test ! -e "$lib/orbit/$other.py"
test ! -e "$lib/orbit/$excluded"
grep -q -- " --$ui$" "$desktop"
grep -q -- ' --mando$' "$desktop"
if grep -q -- " --$other$" "$desktop"; then exit 1; fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
export HOME="$tmp" XDG_RUNTIME_DIR="$tmp" PYTHONDONTWRITEBYTECODE=1
export XDG_CONFIG_HOME="$tmp/config" XDG_CACHE_HOME="$tmp/cache" PYTHONNOUSERSITE=1
export PATH="$prefix/bin:$PATH" PYTHONPATH="$lib" LIBGL_ALWAYS_SOFTWARE=1
export QT_QPA_PLATFORMTHEME=basic QT_FORCE_STDERR_LOGGING=1
export DBUS_SESSION_BUS_ADDRESS=unix:path=/nonexistent
orbit-link --version
openssl version
orbit-link --demo --status > demo.json
python3 - <<'PY'
import json
from gi.repository import Gio
from orbit import direct, hub, identity, plugins, service, transfers, wire
assert Gio.TlsBackend.get_default().supports_tls(), "Missing GIO TLS provider"
with open("demo.json") as demo:
    assert json.load(demo)["devices"]
PY
# The UI tests put their parent directory on sys.path. Copy them away from
# the checkout so they cannot load modules missing from the package.
mkdir tests
cp "$src"/tests/test_*.py "$src/tests/${ui}_smoke.py" tests/
timeout 120 python3 -m unittest discover -s tests -p 'test_*.py' -v
if [ "$ui" = gtk ]; then
    timeout 60 xvfb-run -a python3 tests/gtk_smoke.py
else
    timeout 60 python3 tests/qt_smoke.py
fi
