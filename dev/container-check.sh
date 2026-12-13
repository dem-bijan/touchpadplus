#!/usr/bin/env bash
# Runs INSIDE a fresh distribution container (see distro-test.sh) and plays a friend installing TouchPad+.
set -u
LABEL="$1"   # not NAME: /etc/os-release overwrites that
OUT="/out/$LABEL"
rm -rf "$OUT"; mkdir -p "$OUT"; chmod 777 "$OUT"
say() { printf '%s\n' "$*" | tee -a "$OUT/summary.txt"; }

# shellcheck disable=SC1091
. /etc/os-release
say "system: $PRETTY_NAME"

# Test tooling only, which a friend does not need: sudo, a virtual display, a session bus.
# NO_SUDO=1 leaves sudo out, to test a system that only has su (stock Debian).
SUDO_PKG=sudo; [ "${NO_SUDO:-0}" = 1 ] && SUDO_PKG=''

case " $ID ${ID_LIKE:-} " in
    *" debian "*|*" ubuntu "*)
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq >/dev/null && apt-get install -y -qq $SUDO_PKG xvfb dbus >/dev/null 2>"$OUT/prep.err"
        [ "${STALE_LISTS:-0}" = 1 ] && rm -rf /var/lib/apt/lists/* ;;
    *" fedora "*) dnf install -y -q $SUDO_PKG util-linux dbus-daemon >/dev/null 2>"$OUT/prep.err"
                  dnf install -y -q xorg-x11-server-Xvfb >/dev/null 2>>"$OUT/prep.err" || true ;;  # RHEL 10 has no X server
    *" arch "*)   pacman -Syu --noconfirm --needed $SUDO_PKG xorg-server-xvfb dbus >/dev/null 2>"$OUT/prep.err" ;;
    *" suse "*)   zypper --non-interactive -q install $SUDO_PKG xorg-x11-server-Xvfb xvfb-run dbus-1-daemon dbus-1-tools >/dev/null 2>"$OUT/prep.err" ;;
esac
useradd -m -s /bin/bash friend
if [ "${NO_SUDO:-0}" = 1 ]; then
    # a throwaway container: let su work without a password prompt, which the test cannot type
    sed -i '1i auth sufficient pam_permit.so' /etc/pam.d/su
    chmod 666 "$(readlink -f /dev/stdin)" 2>/dev/null   # the terminal docker attached, so the unprivileged user may open /dev/tty
    command -v sudo >/dev/null && say "WARNING: sudo is installed, this is not a no-sudo test"
    say "privilege escalation: su only (no sudo on this system)"
else
    echo 'friend ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/friend
    chmod 440 /etc/sudoers.d/friend
fi
if [ "${NO_SUDO:-0}" = 1 ]; then
    # keep the controlling terminal, as a friend typing in a terminal window has one (plain -c starts a new session)
    as_friend() { su friend --session-command "cd ~ && $*"; }
elif command -v su >/dev/null; then
    as_friend() { su friend -c "cd ~ && $*"; }
else
    as_friend() { runuser -l friend -c "cd ~ && $*"; }   # minimal RHEL 10 images have runuser but no su
fi

# 1. the installer, exactly as a friend would run it
as_friend "cat /work/installer.sh | bash -s -- --yes" > "$OUT/install.log" 2>&1   # piped, like curl | bash
rc=$?
say "installer exit status: $rc"
grep -E "^[0-9]/5|^  [✓!✗]" "$OUT/install.log" | sed 's/^/  /' | tee -a "$OUT/summary.txt" >/dev/null

# 2. what it left behind
if [ -f /etc/udev/rules.d/70-touchpadplus.rules ] && [ -f /etc/modules-load.d/touchpadplus.conf ]; then
    say "root step: rule and module list installed"
else
    say "root step: MISSING FILES"
fi
command -v udevadm >/dev/null && udevadm verify /etc/udev/rules.d/70-touchpadplus.rules >"$OUT/udev-verify.txt" 2>&1 \
    && say "udev rule: passes udevadm verify"
as_friend "test -x ~/.local/bin/touchpadplus && ~/.local/bin/touchpadplus --version" >> "$OUT/summary.txt" 2>&1
# shellcheck disable=SC2088  # the tilde is expanded by the inner shell, as the friend user
as_friend "~/.local/bin/touchpadplus doctor" > "$OUT/doctor.txt" 2>&1
say "doctor:"; sed 's/^/  /' "$OUT/doctor.txt" | tee -a "$OUT/summary.txt" >/dev/null

# 3. the unit tests, on this distribution's Python
as_friend "cd /src && python3 -m unittest discover -s tests -t . 2>&1 | grep -E '^(Ran|OK|FAILED)'" > "$OUT/tests.txt" 2>&1
say "unit tests ($(python3 --version 2>&1)): $(tr '\n' ' ' < "$OUT/tests.txt")"

# 4. the settings window: does it start, render and save, with this distribution's GTK and libadwaita?
if ! command -v xvfb-run >/dev/null; then
    say "settings window: not started (this system has no virtual X display to run it on)"
    if as_friend "python3 -c \"import sys; sys.path.insert(0, '\$HOME/.local/share/touchpadplus'); from touchpadplus import gui\"" >"$OUT/gui.log" 2>&1; then
        say "  but its libraries import fine here"
    else
        say "  and its libraries do NOT import: $(tail -1 "$OUT/gui.log")"
    fi
elif as_friend "test -x ~/.local/bin/touchpadplus-gui" 2>/dev/null; then
    as_friend "mkdir -p /tmp/fb && cd /tmp && XVFB_FBDIR=/tmp/fb GDK_BACKEND=x11 GSK_RENDERER=cairo timeout 120 dbus-run-session -- xvfb-run -a -s '-screen 0 1280x800x24 -fbdir /tmp/fb' python3 /work/dev/gui_smoke.py $OUT/gui.png" \
        > "$OUT/gui.log" 2>&1
    say "settings window: $(grep -E 'GUI-(OK|FUNC)' "$OUT/gui.log" | tr '\n' ' ')"
    grep -qE 'GUI-OK' "$OUT/gui.log" || { say "settings window: FAILED, last lines:"; tail -8 "$OUT/gui.log" | sed 's/^/    /' | tee -a "$OUT/summary.txt" >/dev/null; }
else
    say "settings window: not installed on this system ($(grep -E 'settings window' "$OUT/install.log" | head -1 | sed 's/^ *[!✓] //'))"
    as_friend "python3 ~/.local/share/touchpadplus/bin/touchpadplus-gui" > "$OUT/gui.log" 2>&1
    say "  launcher says: $(head -1 "$OUT/gui.log")"
fi
exit 0
