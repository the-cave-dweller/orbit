#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Personal installation, or stage a distribution package with DESTDIR and PREFIX.
set -euo pipefail
cd "$(dirname "$0")"
prefix="${PREFIX:-$HOME/.local}"
dest="${DESTDIR:-}$prefix"
app_id=io.github.the_cave_dweller.Orbit
lib="$dest/share/orbit-link"
desktop="$dest/share/applications/$app_id.desktop"
icon="$dest/share/icons/hicolor/scalable/apps/$app_id.svg"
bin="$dest/bin/orbit-link"
if [[ "$prefix" != /* || "$prefix" == *'"'* || "$prefix" == *'%'* || "$prefix" == *$'\n'* ]]; then
  echo "Selecciona un prefijo absoluto sin comillas ni signos de porcentaje." >&2
  exit 1
fi
if [[ -z "${DESTDIR:-}" && -e "$bin" && "$(readlink -f "$bin")" != "$lib/iniciar" ]]; then
  echo "Ya hay otro programa en $bin. Usa ./iniciar desde esta carpeta." >&2
  exit 1
fi
install -d "$lib/orbit" "$(dirname "$bin")" "$(dirname "$desktop")" "$(dirname "$icon")" "$dest/share/doc/orbit-link"
install -m 644 orbit/*.py orbit/*.qml orbit/*.css orbit/*.svg "$lib/orbit/"
install -m 755 iniciar "$lib/iniciar"
install -m 644 orbit/orbit.svg "$icon"
doc="$dest/share/doc/orbit-link"
install -d "$doc/docs" "$doc/orbit" "$doc/packaging"
install -m 644 README.md README.es.md LICENSE "$doc/"
install -m 644 docs/*.md docs/*.png "$doc/docs/"
install -m 644 orbit/orbit.svg "$doc/orbit/"
install -m 644 packaging/control "$doc/packaging/"
ln -sfn ../share/orbit-link/iniciar "$bin"
if [[ "$prefix" = /usr ]]; then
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
Path(dest).write_text(text)
PY
fi
if [[ -z "${DESTDIR:-}" ]]; then
  echo "Orbit está disponible en el menú de aplicaciones y en $bin"
fi
