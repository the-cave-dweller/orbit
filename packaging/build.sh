#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$(realpath -m "${2:-$root/dist}")"
cd "$root"
mkdir -p "$out"
temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"' EXIT
case "${1:-}" in
    deb)
        DESTDIR="$temp/pkg" PREFIX=/usr ./instalar.sh
        install -Dm644 packaging/control "$temp/pkg/DEBIAN/control"
        dpkg-deb --root-owner-group --build "$temp/pkg" "$out/"
        ;;
    arch)
        cp -r orbit data docs LICENSE README.md README.es.md instalar.sh iniciar packaging/PKGBUILD "$temp/"
        install -Dm644 packaging/control "$temp/packaging/control"
        cd "$temp"
        export PKGDEST="$out" BUILDDIR="$temp/build"
        mkdir -p "$BUILDDIR"
        makepkg --noconfirm --clean
        ;;
    *)
        echo "Uso: $0 {deb|arch} [directorio de salida]" >&2
        exit 2
        ;;
esac
