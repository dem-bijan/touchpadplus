#!/usr/bin/env bash
# The one part of TouchPad+ that needs root. install.sh runs this for you; to run it yourself:
#
#     sudo bash packaging/setup-system.sh            set up
#     sudo bash packaging/setup-system.sh --remove   take it away again
#
# It does two things:
#   1. a udev rule so whoever is logged in at the machine can read the touchpad and create the virtual
#      touchpad that pointer lock needs (no group changes, no reboot)
#   2. loads the uinput kernel module now and at every boot
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "This needs root: sudo bash $0 $*" >&2; exit 1; }

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RULE=/etc/udev/rules.d/70-touchpadplus.rules
MODULES=/etc/modules-load.d/touchpadplus.conf

reload_udev() {
    command -v udevadm >/dev/null 2>&1 || return 0
    udevadm control --reload 2>/dev/null || true
    udevadm trigger --subsystem-match=input --subsystem-match=misc 2>/dev/null || true
    udevadm settle --timeout=5 2>/dev/null || true
}

if [ "${1:-}" = "--remove" ]; then
    rm -f "$RULE" "$MODULES" /etc/udev/rules.d/99-touchpadplus.rules
    reload_udev
    echo "touchpad access removed"
    exit 0
fi

install -D -m 0644 "$here/70-touchpadplus.rules" "$RULE"
rm -f /etc/udev/rules.d/99-touchpadplus.rules   # the name older versions used
mkdir -p /etc/modules-load.d
echo uinput > "$MODULES"
modprobe uinput 2>/dev/null || echo "note: could not load the uinput module right now; it loads at the next boot" >&2
reload_udev
echo "touchpad access configured"
