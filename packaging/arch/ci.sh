#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
pacman -Syu --noconfirm --needed xorg-server-xvfb xorg-xauth ttf-dejavu
useradd -m builder
runuser -u builder -- bash /src/packaging/build.sh arch /home/builder/packages
cp /home/builder/packages/*.pkg.tar.zst /src/out/
for ui in gtk qt; do
    set -- /src/out/orbit-link-"$ui"-*-x86_64.pkg.tar.zst
    test "$#" -eq 1
    pacman -Qip "$1"
    if [ "$ui" = qt ]; then pacman -R --noconfirm orbit-link-gtk; fi
    pacman -U --noconfirm "$1"
    pacman -Q "orbit-link-$ui" glib-networking openssl
    if pacman -Q kdeconnect 2>/dev/null; then
        echo "The package pulled in KDE Connect" >&2
        exit 1
    fi
    if [ "$ui" = qt ] && pacman -Q orbit-link-gtk 2>/dev/null; then exit 1; fi
    sh /src/packaging/ci-check.sh "$ui"
done
