#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail

out=$(realpath -m "${1:?Supply an output directory}")
cd "$(dirname "$0")/../.."
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
arch=$(dpkg --print-architecture)
version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' orbit/__init__.py)
dpkg --validate-version "$version"

for ui in gtk qt; do
    package="orbit-link-$ui"
    stage="$work/$package"
    ORBIT_UI="$ui" PREFIX=/usr DESTDIR="$stage" bash ./instalar.sh
    case "$ui" in
        gtk)
            other=qt
            frontend="GTK 4 and libadwaita"
            deps="gir1.2-adw-1 (>= 1.5), gir1.2-gtk-4.0 (>= 4.12),
 gir1.2-pango-1.0, adwaita-icon-theme, librsvg2-common"
            ;;
        qt)
            other=gtk
            frontend="Qt Quick"
            deps="python3-pyside6.qtcore (>= 6.8), python3-pyside6.qtgui,
 python3-pyside6.qtquick, python3-pyside6.qtqml, python3-pyside6.qtsvg,
 qml6-module-qtqml, qml6-module-qtqml-models, qml6-module-qtqml-workerscript,
 qml6-module-qtquick, qml6-module-qtquick-controls, qml6-module-qtquick-dialogs,
 qml6-module-qtquick-templates, qml6-module-qtquick-layouts, qml6-module-qtquick-window,
 qt6-qpa-plugins, qt6-svg-plugins, qt6-wayland"
            ;;
    esac

    install -d "$stage/DEBIAN"
    ln -s orbit-link "$stage/usr/share/doc/$package"
    ln -s LICENSE "$stage/usr/share/doc/orbit-link/copyright"
    # Target the old combined package with a versioned conflict. The two
    # variants provide an unversioned virtual package and replace each other.
    cat > "$stage/DEBIAN/control" <<EOF
Package: $package
Version: $version-1
Architecture: $arch
Section: net
Priority: optional
Maintainer: the-cave-dweller <53988947+the-cave-dweller@users.noreply.github.com>
Homepage: https://github.com/the-cave-dweller/orbit
Installed-Size: $(du -sk --apparent-size "$stage/usr" | cut -f1)
Provides: orbit-link
Conflicts: orbit-link-$other, orbit-link (>= 0)
Replaces: orbit-link-$other, orbit-link
Depends: python3 (>= 3.10), python3-gi, gir1.2-glib-2.0, glib-networking, openssl,
 $deps
Description: Orbit - remote control and device sharing ($frontend)
 Pair devices, share files, control media and use a remote touchpad and
 keyboard with Orbit's own implementation of the KDE Connect protocol.
EOF
    dpkg-deb --root-owner-group --build "$stage" "$out"
done
