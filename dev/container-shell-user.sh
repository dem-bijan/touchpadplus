#!/usr/bin/env bash
# Runs as an ordinary user inside the container, once per phase, each in its own D-Bus session (like a login):
#   install   the real installer, as a friend would run it
#   scenario  a headless GNOME Shell starts, loads the extension, and the settings window is put in front of a
#             sharp striped backdrop; screenshots are measured to see whether the backdrop is really blurred
set -u
[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ] || exec dbus-run-session -- bash "$0" "$@"
phase="$1"
cd "$HOME" || exit 1
say() { printf '%s\n' "$*" | tee -a "$OUT/summary.txt"; }
check() {  # check <description> <command...>
    local what="$1"; shift
    if "$@" >/dev/null 2>&1; then say "  ✓ $what"; else say "  ✗ $what"; fi
}
EXT="$HOME/.local/share/gnome-shell/extensions/touchpadplus-glass@touchpadplus"
APP="$HOME/.local/share/touchpadplus"
state() { (cd "$APP" && python3 -c 'from touchpadplus import glass; print(glass.blur_state())' 2>/dev/null); }

if [ "$phase" = install ]; then
    # Packages are in already, and a container has no systemd or udev, so only the app and the extension are installed.
    bash /work/installer.sh --yes --no-deps --no-system --no-service >"$OUT/install.log" 2>&1
    say "installer exit status: $?"
    sed -n '/^5\/5/,/^Check/p' "$OUT/install.log" | grep -v '^Check' | sed 's/^/  /' | tee -a "$OUT/summary.txt" >/dev/null
    check "extension files installed" test -f "$EXT/extension.js"
    check "extension enabled in the session settings" bash -c "gsettings get org.gnome.shell enabled-extensions | grep -q touchpadplus-glass"
    exit 0
fi

# ---- scenario ---------------------------------------------------------------------------------------
HELPER="$HOME/.local/share/gnome-shell/extensions/glass-test-helper@local"
mkdir -p "$HELPER"
cp /work/dev/shell-helper/glass-test-helper@local/extension.js "$HELPER/"
printf '{"uuid": "glass-test-helper@local", "name": "helper", "description": "test only", "shell-version": ["%s"], "version": 1}\n' \
    "$SHELL_MAJOR" >"$HELPER/metadata.json"
python3 - <<'PY'
import ast, subprocess
now = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"], capture_output=True, text=True).stdout
names = ast.literal_eval(now.strip().replace("@as ", ""))
subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", repr(names + ["glass-test-helper@local"])], check=True)
PY
gsettings set org.gnome.shell welcome-dialog-last-shown-version '999'

export GLASS_TRIGGER="$HOME/trigger"
SOCK=glass-test
CFG="$HOME/.config/touchpadplus/gui.toml"
mkdir -p "$(dirname "$CFG")"
# shellcheck disable=SC2329  # run by the trap below
cleanup() { jobs -p | xargs -r kill 2>/dev/null; wait 2>/dev/null; }
trap cleanup EXIT

gnome-shell --headless --wayland --no-x11 --wayland-display="$SOCK" --virtual-monitor 1280x800 >"$OUT/shell.log" 2>&1 &
for _ in $(seq 1 120); do [ -S "$XDG_RUNTIME_DIR/$SOCK" ] && break; sleep 0.5; done
if [ ! -S "$XDG_RUNTIME_DIR/$SOCK" ]; then
    say "  ✗ the Shell did not start; its log ends:"
    tail -12 "$OUT/shell.log" | sed 's/^/      /' | tee -a "$OUT/summary.txt" >/dev/null
    exit 0
fi
export WAYLAND_DISPLAY="$SOCK" GDK_BACKEND=wayland GSK_RENDERER=cairo GTK_A11Y=none
python3 /work/dev/shell-backdrop.py >"$OUT/backdrop.log" 2>&1 &
sleep 4
"$HOME/.local/bin/touchpadplus-gui" >"$OUT/gui.log" 2>&1 &
sleep 7

cmd() { echo "$*" >"$GLASS_TRIGGER"; for _ in $(seq 1 60); do [ -e "$GLASS_TRIGGER" ] || break; sleep 0.25; done; sleep 0.8; }
shot() { rm -f "$OUT/$1.png"; cmd shot "$OUT/$1.png"; for _ in $(seq 1 60); do [ -s "$OUT/$1.png" ] && break; sleep 0.25; done; }
setcfg() { printf '%s\n' "$@" >"$CFG"; sleep 1.5; }

cmd hideoverview; sleep 2
cmd info
{
    echo "--- bus names"; gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ListNames
    echo "--- via org.gnome.Shell.Extensions"; gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.GetExtensionInfo touchpadplus-glass@touchpadplus
    echo "--- via org.gnome.Shell"; gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.gnome.Shell.Extensions.GetExtensionInfo touchpadplus-glass@touchpadplus
    echo "--- all extensions"; gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.gnome.Shell.Extensions.ListExtensions
} >"$OUT/dbus-debug.txt" 2>&1
say "  extension state after login: $(state)"
setcfg "transparency = 60" "blur = 0";  shot blur0
setcfg "transparency = 60" "blur = 24"; shot blur24
cmd disable; sleep 2; off="$(state)"; shot disabled
cmd enable;  sleep 2; on="$(state)";  shot enabled
say "  after disable: $off, after enable: $on"

frame="$(grep -o 'HELPER info frame=[-0-9]*,[-0-9]* [0-9]*x[0-9]*' "$OUT/shell.log" | tail -1 | sed 's/.*frame=//; s/[,x]/ /g')"
say "  window frame (x y w h): ${frame:-unknown}"
if [ -s "$OUT/blur0.png" ] && [ -s "$OUT/blur24.png" ] && [ -n "$frame" ]; then
    # Measure a patch of pure glass: the empty lower-left of the window, where nothing but the backdrop shows through.
    read -r fx fy _ _ <<<"$frame"
    box="$((fx + 50)) $((fy + 452)) 320 120"
    # shellcheck disable=SC2086
    s0="$(python3 /work/dev/blur_metric.py "$OUT/blur0.png" $box)"
    # shellcheck disable=SC2086
    s24="$(python3 /work/dev/blur_metric.py "$OUT/blur24.png" $box)"
    ratio="$(awk -v a="$s24" -v b="$s0" 'BEGIN { printf "%.2f", (b > 0 ? a / b : 1) }')"
    verdict=$(awk -v r="$ratio" 'BEGIN { print (r < 0.5) ? "✓ the backdrop is blurred" : "✗ the backdrop is NOT blurred" }')
    say "  sharpness behind the glass: $s0 without blur, $s24 with blur 24 (ratio $ratio)  $verdict"
else
    say "  ✗ no screenshots to measure (see $OUT/shell.log)"
fi
errors="$(grep -E 'JS ERROR|touchpadplus-glass.*(rror|ailed)' "$OUT/shell.log" | head -5)"
if [ -z "$errors" ]; then say "  ✓ no JavaScript errors from the extension"; else say "  ✗ errors in the Shell log:"; echo "$errors" | sed 's/^/      /' | tee -a "$OUT/summary.txt" >/dev/null; fi
exit 0
