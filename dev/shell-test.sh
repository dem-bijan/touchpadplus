#!/usr/bin/env bash
# Tests the glass-blur GNOME Shell extension in a REAL (headless) GNOME Shell, one fresh Fedora container per
# GNOME version, using the real installer. Fedora releases map to GNOME versions: 40=46, 41=47, 42=48, 43=49 ...
#
#     bash dev/shell-test.sh                 several Fedora releases
#     bash dev/shell-test.sh fedora:42       just one
#     GPU=1 bash dev/shell-test.sh ...       give the container the host's /dev/dri (if software rendering fails)
#     OUT=/some/dir bash dev/shell-test.sh   where the logs and screenshots go
#
# GNOME Shell is a large download, so each release gets an image (touchpadplus-shell:fedora-NN) that is built once and
# reused. Remove them with:  docker rmi $(docker images -q 'touchpadplus-shell')
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

OUT="${OUT:-/tmp/touchpadplus-shell-results}"
IMAGES=("$@")
[ "${#IMAGES[@]}" -gt 0 ] || IMAGES=(fedora:40 fedora:41 fedora:42 fedora:43 fedora:44 fedora:45)

bash make-dist.sh >/dev/null
mkdir -p "$OUT"
chmod 777 "$OUT"

for img in "${IMAGES[@]}"; do
    label="${img//[:\/]/-}"
    tag="touchpadplus-shell:$label"
    echo "=== $img"
    if ! docker image inspect "$tag" >/dev/null 2>&1; then
        echo "    building $tag (downloads GNOME Shell once)"
        docker build -q -t "$tag" - >/dev/null <<DOCKERFILE
FROM $img
RUN dnf install -y -q --setopt=install_weak_deps=False gnome-shell mutter python3-gobject gtk4 libadwaita \\
        dbus-daemon dconf glib2 gsettings-desktop-schemas mesa-dri-drivers mesa-libEGL mesa-libgbm \\
        dejavu-sans-fonts adwaita-icon-theme procps-ng \\
    && useradd -m -s /bin/bash friend \\
    && install -d -m 700 -o friend -g friend /tmp/xdg-friend
DOCKERFILE
    fi
    extra=()
    [ "${GPU:-0}" = 1 ] && extra=(--device /dev/dri)
    docker run --rm "${extra[@]}" \
        -v "$PWD/dist/touchpadplus-installer.sh:/work/installer.sh:ro" \
        -v "$PWD/dev:/work/dev:ro" -v "$OUT:/out" \
        "$tag" bash /work/dev/container-shell.sh "$label" || echo "container for $img exited with $?"
    [ -f "$OUT/$label/summary.txt" ] && sed 's/^/    /' "$OUT/$label/summary.txt"
done
echo "logs and screenshots: $OUT"
