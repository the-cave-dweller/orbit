#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Run as root in Alpine 3.25 with the checkout at /src and writable /src/out.
set -eu

apk add --no-cache xvfb-run dbus font-dejavu
apk add --no-cache --virtual .orbit-build abuild bash binutils pax-utils
# abuild names its key after the user and the current second. Use a unique
# account per architecture so simultaneous builds produce distinct key names.
builder="orbit-$(apk --print-arch)"
adduser -D "$builder"
addgroup "$builder" abuild
cd "/home/$builder"
mkdir tree
cp -a /src/README*.md /src/LICENSE /src/data /src/docs /src/iniciar \
    /src/instalar.sh /src/orbit /src/packaging tree/
chown -R "$builder:$builder" tree

# Trust this container's temporary build key for the install tests.
su - "$builder" -c 'abuild-keygen -a -n'
cp .config/abuild/*.rsa.pub /etc/apk/keys/
su - "$builder" -c 'cd tree/packaging/alpine && abuild -d -P "$HOME/packages"'
apk del --no-cache .orbit-build

# Keep downloaded dependencies in the container cache for the second install.
cd "packages/packaging/$(apk --print-arch)"
set -- ./*.apk
test "$#" -eq 2
apk verify "$@"
check_install() {
    if apk info -e kdeconnect || apk info -e kdeconnectd; then
        echo "The package pulled in KDE Connect" >&2
        exit 1
    fi
    sh /src/packaging/ci-check.sh "$1"
}
apk add --cache-packages ./orbit-link-gtk-*.apk
check_install gtk
if apk add ./orbit-link-qt-*.apk; then
    echo "Both Orbit variants were accepted together" >&2
    exit 1
fi
apk del orbit-link-gtk
apk add ./orbit-link-qt-*.apk
check_install qt
cp "$@" /src/out/
# Bundle only the public half for verification outside the container.
cp "/home/$builder/.config/abuild/"*.rsa.pub /src/out/
