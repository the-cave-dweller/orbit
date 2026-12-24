#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Personal installation, or stage a distribution package with DESTDIR and PREFIX.
set -eu
cd "$(dirname "$0")"
prefix="${PREFIX:-$HOME/.local}"
dest="${DESTDIR:-}$prefix"
app_id=io.github.the_cave_dweller.Orbit
lib="$dest/share/orbit-link"
desktop="$dest/share/applications/$app_id.desktop"
icon="$dest/share/icons/hicolor/scalable/apps/$app_id.svg"
bin="$dest/bin/orbit-link"
ui="${ORBIT_UI:-both}"
case "$ui" in
  gtk|qt|both) ;;
  *) echo 'ORBIT_UI debe ser gtk, qt o both.' >&2; exit 2 ;;
esac
case "$prefix" in
  *'"'*|*'%'*|*'
'*) echo "Selecciona un prefijo sin comillas, saltos de línea ni signos de porcentaje." >&2; exit 1 ;;
  /*) ;;
  *) echo "Selecciona un prefijo absoluto." >&2; exit 1 ;;
esac
if [ -z "${DESTDIR:-}" ] && [ -e "$bin" ] && [ "$(readlink -f "$bin")" != "$lib/iniciar" ]; then
  echo "Ya hay otro programa en $bin. Usa ./iniciar desde esta carpeta." >&2
  exit 1
fi
install -d "$lib/orbit" "$(dirname "$bin")" "$(dirname "$desktop")" "$(dirname "$icon")" "$dest/share/doc/orbit-link"
install -m 644 orbit/__init__.py orbit/__main__.py orbit/backend.py orbit/client.py orbit/demo.py \
    orbit/identity.py orbit/direct.py orbit/hub.py orbit/plugins.py orbit/service.py orbit/transfers.py orbit/wire.py \
    orbit/preferences.py orbit/protocol.py orbit/state.py orbit/orbit.svg "$lib/orbit/"
if [ "$ui" != qt ]; then
  install -m 644 orbit/gtk.py orbit/gtk.css "$lib/orbit/"
fi
if [ "$ui" != gtk ]; then
  install -m 644 orbit/qt.py orbit/Orbit.qml "$lib/orbit/"
fi
install -m 755 iniciar "$lib/iniciar"
install -m 644 orbit/orbit.svg "$icon"
doc="$dest/share/doc/orbit-link"
install -d "$doc/docs" "$doc/orbit" "$doc/packaging"
install -m 644 README.md README.es.md LICENSE "$doc/"
install -m 644 docs/*.md docs/*.png "$doc/docs/"
install -m 644 orbit/orbit.svg "$doc/orbit/"
install -m 644 packaging/control "$doc/packaging/"
ln -sfn ../share/orbit-link/iniciar "$bin"
if [ "$prefix" = /usr ]; then
  install -m 644 "data/$app_id.desktop" "$desktop"
else
  python3 - "$prefix" "data/$app_id.desktop" "$desktop" <<'PY'
from pathlib import Path
import sys
prefix, template, dest = sys.argv[1:]
text = Path(template).read_text()
path = prefix + "/bin/orbit-link"
executable = path.replace('\\', '\\\\\\\\').replace('$', '\\\\$').replace(chr(96), '\\\\' + chr(96))
text = text.replace("Exec=orbit-link", 'Exec="' + executable + '"')
text = text.replace('TryExec="' + executable + '"', 'TryExec=' + path)
text = text.replace("Icon=io.github.the_cave_dweller.Orbit",
                    "Icon=" + prefix + "/share/icons/hicolor/scalable/apps/io.github.the_cave_dweller.Orbit.svg")
Path(dest).write_text(text)
PY
fi
case "$ui" in
  gtk) sed -i '/^\[Desktop Action Qt\]/,/^$/d;s/^Actions=.*/Actions=Remote;Gtk;/' "$desktop" ;;
  qt)  sed -i '/^\[Desktop Action Gtk\]/,$d;s/^Actions=.*/Actions=Remote;Qt;/' "$desktop" ;;
esac
if [ -z "${DESTDIR:-}" ]; then
  echo "Orbit está instalado en $bin"
fi
