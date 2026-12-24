#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
cd "$(dirname "$0")/.."
suite=loopback
if [[ "${2:-}" == "volume" ]]; then
    export ORBIT_TEST_VOLUME=1
    suite=volume
fi
src=$(realpath "${1:?Pass the kdeconnect-kde source tree}")
exec bwrap --unshare-net --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /run \
    --ro-bind "$src" "$src" --ro-bind "$PWD" "$PWD" --chdir "$PWD" \
    --setenv ORBIT_TEST_LAN 1 -- bash "tests/$suite.sh" "$src"
