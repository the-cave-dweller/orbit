#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
set -eu
cd /src
export DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1
apt-get update
apt-get install -y --no-install-recommends python3 dbus-daemon xvfb xauth fonts-dejavu-core

bash packaging/debian/build.sh /src/out
arch=$(dpkg --print-architecture)
for ui in gtk qt; do
    set -- /src/out/orbit-link-"${ui}"_*_"${arch}".deb
    test "$#" -eq 1
    dpkg-deb --info "$1"
    test "$(dpkg-deb --field "$1" Architecture)" = "$arch"
    test "$(dpkg-deb --field "$1" Installed-Size)" -gt 0
    apt-get install -y --no-install-recommends "$1"
    test "$(dpkg-query -W -f='${db:Status-Status}' "orbit-link-$ui")" = installed
    if [ "$ui" = qt ]; then
        test "$(dpkg-query -W -f='${db:Status-Status}' orbit-link-gtk 2>/dev/null || true)" != installed
        apt-get install -y --no-install-recommends python3-pyside6.qttest
    fi
    if dpkg-query -W -f='${db:Status-Status}\n' kdeconnect kdeconnectd 2>/dev/null | grep -qx installed; then
        echo "The package pulled in KDE Connect" >&2
        exit 1
    fi
    sh /src/packaging/ci-check.sh "$ui"
done
