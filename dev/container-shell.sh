#!/usr/bin/env bash
# Runs INSIDE a container of the image that shell-test.sh builds (Fedora + GNOME Shell), as root: reports the
# versions, then hands over to an ordinary user.
set -u
LABEL="$1"
OUT="/out/$LABEL"
rm -rf "$OUT"; mkdir -p "$OUT"; chmod 777 "$OUT"
: >"$OUT/summary.txt"; chmod 666 "$OUT/summary.txt"   # the user below appends to it too
say() { printf '%s\n' "$*" | tee -a "$OUT/summary.txt"; }

# shellcheck disable=SC1091
. /etc/os-release
say "system: $PRETTY_NAME"
SHELL_MAJOR="$(gnome-shell --version | grep -oE '[0-9]+' | head -1)"
say "GNOME Shell $SHELL_MAJOR (mutter $(rpm -q --qf '%{VERSION}' mutter), GTK $(rpm -q --qf '%{VERSION}' gtk4)," \
    "libadwaita $(rpm -q --qf '%{VERSION}' libadwaita))"

# A container is not a systemd system, but package scriptlets leave /run/systemd behind, which makes the Shell expect
# logind. Remove it so the Shell takes its no-systemd path, and give it a system bus so other lookups fail politely.
rm -rf /run/systemd
mkdir -p /run/dbus
rm -f /run/dbus/pid
dbus-daemon --system --fork >"$OUT/system-bus.log" 2>&1 || say "  (no system bus: $(head -1 "$OUT/system-bus.log"))"

for phase in install scenario; do
    runuser -u friend -- env HOME=/home/friend XDG_RUNTIME_DIR=/tmp/xdg-friend OUT="$OUT" SHELL_MAJOR="$SHELL_MAJOR" \
        bash /work/dev/container-shell-user.sh "$phase"
done
exit 0
