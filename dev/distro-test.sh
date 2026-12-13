#!/usr/bin/env bash
# Tries the installer on fresh containers of several Linux distributions.
#
# A container has no real touchpad, sound server or desktop, so it cannot prove those. It does test what breaks
# most often on other systems: package names, Python and GTK/libadwaita versions, the installer itself, the unit
# tests, and whether the settings window starts and renders.
#
#     bash dev/distro-test.sh                  every distribution below
#     bash dev/distro-test.sh fedora:latest    just one
#     NO_SUDO=1 bash dev/distro-test.sh debian:12   a system with only su, no sudo
#     OUT=/some/dir bash dev/distro-test.sh    where the logs and screenshots go
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

OUT="${OUT:-/tmp/touchpadplus-distro-results}"
IMAGES=("$@")
[ "${#IMAGES[@]}" -gt 0 ] || IMAGES=(ubuntu:22.04 ubuntu:24.04 ubuntu:26.04 debian:12 debian:13 fedora:40 fedora:latest archlinux:latest opensuse/tumbleweed:latest almalinux:9 almalinux:10)

bash make-dist.sh >/dev/null
mkdir -p "$OUT"
chmod 777 "$OUT"

for img in "${IMAGES[@]}"; do
    name="${img//[:\/]/-}"
    echo "=== $img"
    stale=0; [ "$img" = ubuntu:24.04 ] && stale=1   # also covers apt with empty package lists
    tty=(); [ "${NO_SUDO:-0}" = 1 ] && tty=(-t)   # su needs a terminal to ask for the root password
    docker run --rm "${tty[@]}" -e STALE_LISTS="$stale" -e NO_SUDO="${NO_SUDO:-0}" \
        -v "$PWD/dist/touchpadplus-installer.sh:/work/installer.sh:ro" \
        -v "$PWD/dev:/work/dev:ro" -v "$PWD:/src:ro" -v "$OUT:/out" \
        "$img" bash /work/dev/container-check.sh "$name" || echo "container for $img exited with $?"
    [ -f "$OUT/$name/summary.txt" ] && sed 's/^/    /' "$OUT/$name/summary.txt"
done
echo "logs and screenshots: $OUT"
