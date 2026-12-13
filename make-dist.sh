#!/usr/bin/env bash
# Builds dist/touchpadplus-installer.sh: ONE file to send to friends. It carries the whole app.
#
#     bash make-dist.sh
#
# They run:  bash touchpadplus-installer.sh      or      curl -fsSL <address of the file> | bash
#
# The file is plain ASCII (the app is base64 text after a marker line), so it survives chat apps, e-mail and being
# pasted into a gist, which a binary payload would not.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' touchpadplus/__init__.py)"
[ -n "$version" ] || { echo "cannot read the version from touchpadplus/__init__.py" >&2; exit 1; }
out="${DIST_OUT:-dist/touchpadplus-installer.sh}"
mkdir -p "$(dirname "$out")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# what ships: the app, the installer, the docs. Not tests, not caches.
tar --owner=0 --group=0 --numeric-owner --exclude='__pycache__' --exclude='*.pyc' --exclude='touchpadplus/win' \
    -cf - touchpadplus bin packaging gnome-extension assets docs install.sh config.example.toml README.md LICENSE \
    | gzip -9n > "$work/payload.tgz"
sha="$(sha256sum "$work/payload.tgz" | cut -d' ' -f1)"

cat > "$work/stub.sh" <<'STUB'
#!/usr/bin/env bash
# TouchPad+ @VERSION@ installer. One file: the whole app is inside it.
#
#   bash touchpadplus-installer.sh                 install, then check that everything works
#   bash touchpadplus-installer.sh --uninstall     remove it again
#   bash touchpadplus-installer.sh --extract DIR   unpack into DIR, to read the code before running anything
#   bash touchpadplus-installer.sh --help          all options
#
# It also runs straight from a download:  curl -fsSL <address of this file> | bash
# (add  -s -- --uninstall  after bash to pass options).
#
# Needs bash on Linux. It asks for your password when it needs to install packages or set up touchpad access.
[ -n "${BASH_VERSION:-}" ] || { echo "Run this with bash:  bash $0" >&2; exit 1; }

# Everything lives in one function that bash must read completely before it runs anything, so a download that
# was cut short can never execute halfway. The app itself follows the marker line at the end of the file.
# $1 is the name of this file, empty when it comes from a pipe; the rest are the options.
main() {
    set -euo pipefail
    local self="$1" sha256="@SHA256@" start
    shift
    work="$(mktemp -d)"
    trap 'rm -rf "$work"' EXIT

    if [ ! -f "$self" ]; then
        # Piped in (curl | bash, or bash <(curl ...)): the rest of this file can be read only once, so keep a
        # copy to read it from. With no file name it is on standard input, otherwise on that pipe.
        if [ -n "$self" ]; then cat < "$self" > "$work/installer.sh"; else cat > "$work/installer.sh"; fi
        self="$work/installer.sh"
    fi
    start="$(grep -n -m1 '^__TOUCHPADPLUS_PAYLOAD__$' "$self" | cut -d: -f1)"
    [ -n "$start" ] || { echo "This file is incomplete. Download it again." >&2; exit 1; }
    payload() { tail -n +"$((start + 1))" "$self" | base64 -d; }

    if [ "$(payload | sha256sum | cut -d' ' -f1)" != "$sha256" ]; then
        echo "This file is damaged (checksum mismatch). Download or copy it again." >&2
        exit 1
    fi

    if [ "${1:-}" = "--extract" ]; then
        local dest="${2:?usage: bash $0 --extract DIR}"
        mkdir -p "$dest"
        payload | tar -xz -C "$dest"
        echo "Unpacked into $dest. Start the installer with:  bash $dest/install.sh"
        exit 0
    fi

    mkdir "$work/app"
    payload | tar -xz -C "$work/app"
    bash "$work/app/install.sh" "$@"
    exit 0
}
main "${BASH_SOURCE[0]:-}" "$@"; exit $?
__TOUCHPADPLUS_PAYLOAD__
STUB

sed -e "s/@VERSION@/$version/" -e "s/@SHA256@/$sha/" "$work/stub.sh" > "$out"
base64 -w 76 "$work/payload.tgz" >> "$out"
chmod 755 "$out"
echo "Built $out  (version $version, $(du -h "$out" | cut -f1), sha256 of payload ${sha:0:12}...)"
