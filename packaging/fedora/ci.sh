#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Run as root in Fedora 45. Only /src/out needs write access.
set -eu

dnf -y -q install rpm-build python3 shadow-utils util-linux findutils \
    dbus-daemon xorg-x11-server-Xvfb xorg-x11-xauth dejavu-sans-fonts

useradd -m builder
cd /home/builder
mkdir tree
cp -a /src/README*.md /src/LICENSE /src/data /src/docs /src/iniciar \
    /src/instalar.sh /src/orbit /src/packaging tree/
chown -R builder:builder tree
cd tree
for ui in gtk qt; do
    runuser -u builder -- rpmbuild -bb --build-in-place --define "ui $ui" \
        packaging/fedora/orbit-link.spec
done

# Test the installed entry point outside the source tree, including the switch
# between variants that own the same launcher and desktop file.
cd /home/builder
for ui in gtk qt; do
    set -- rpmbuild/RPMS/*/orbit-link-"$ui"-*.rpm
    test "$#" -eq 1
    rpm -qp --requires "$1"
    dnf -y -q install --allowerasing "./$1"
    rpm -q "orbit-link-$ui" glib-networking openssl
    if rpm -q --quiet kdeconnectd; then
        echo "The package pulled in the KDE Connect daemon" >&2
        exit 1
    fi
    if [ "$ui" = qt ] && rpm -q --quiet orbit-link-gtk; then
        echo "The GTK package was not replaced" >&2
        exit 1
    fi
    sh /src/packaging/ci-check.sh "$ui"
    cp "$1" /src/out/
done
