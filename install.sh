#!/usr/bin/env bash
# TouchPad+ installer: one command, any common Linux desktop.
#
#   bash install.sh                install or update, then check that every feature works
#   bash install.sh --uninstall    remove it again (add --purge to delete your settings too)
#   bash install.sh --help
#
# It asks for your password once or twice (package install, touchpad access). Nothing else leaves your home folder.
[ -n "${BASH_VERSION:-}" ] || { echo "Run this with bash:  bash $0" >&2; exit 1; }
set -Eeuo pipefail

# A snap terminal (VS Code) leaks settings that make GTK abort; clear them for everything we start.
case "${GSETTINGS_SCHEMA_DIR:-}" in
    */snap/*)
        unset GSETTINGS_SCHEMA_DIR
        _dirs=""
        IFS=: read -r -a _parts <<<"${XDG_DATA_DIRS:-}"
        for _d in "${_parts[@]+"${_parts[@]}"}"; do
            case "$_d" in ""|*/snap/*) ;; *) _dirs="${_dirs:+$_dirs:}$_d" ;; esac
        done
        export XDG_DATA_DIRS="${_dirs:-/usr/local/share:/usr/share}"
        ;;
esac

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$HERE/touchpadplus/__init__.py" 2>/dev/null || true)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
PREFIX="${TOUCHPADPLUS_PREFIX:-$DATA_HOME/touchpadplus}"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$DATA_HOME/applications"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
APP_ID="io.github.touchpadplus"
MIN_PYTHON="3.9"

ACTION=install; ASSUME_YES=0; DO_DEPS=1; DO_SYSTEM=1; DO_SERVICE=1; DO_EXT=1; LINK=0; PURGE=0; ALLOW_ROOT=0
PY=""; PM=""; OS_NAME="Linux"; GUI_STATE="missing"; GUI_INFO=""; GUI_NEED=""

# ---- output -----------------------------------------------------------------------------------------
if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; D=$'\e[2m'; N=$'\e[0m'
else B=""; G=""; Y=""; R=""; D=""; N=""; fi
step() { printf '\n%s%s%s\n' "$B" "$*" "$N"; }
ok()   { printf '  %s✓%s %s\n' "$G" "$N" "$*"; }
warn() { printf '  %s!%s %s\n' "$Y" "$N" "$*"; }
note() { printf '    %s%s%s\n' "$D" "$*" "$N"; }
die()  { printf '\n%s✗ %s%s\n' "$R" "$*" "$N" >&2; exit 1; }
trap 'printf "\n%s✗ The installer stopped at line %s.%s Fix what is shown above and run it again; repeating is safe.\n" "$R" "$LINENO" "$N" >&2' ERR

usage() {
    cat <<EOF
TouchPad+ installer $VERSION

  bash install.sh [options]

  -y, --yes         do not ask questions
      --no-deps     do not install missing packages
      --no-system   skip the root step (touchpad access)
      --no-service  do not set up the background service
      --no-extension  do not install the GNOME glass blur
      --link        run from this folder instead of copying it (for developers)
      --check       only check what works on this machine
      --uninstall   remove TouchPad+ (with --purge: your settings too)
  -h, --help
EOF
}

# ---- helpers ----------------------------------------------------------------------------------------
have() { command -v "$1" >/dev/null 2>&1; }
shq()  { printf '%q' "$1"; }

ask() {  # ask "question": yes unless the answer starts with n. Scripted runs (no terminal) say yes.
    [ "$ASSUME_YES" = 1 ] && return 0
    { true </dev/tty; } 2>/dev/null || return 0
    local answer=""
    read -r -p "  $1 [Y/n] " answer </dev/tty || true
    case "$answer" in [nN]*) return 1 ;; *) return 0 ;; esac
}

as_root() {  # run a command as root: directly, or with sudo, doas, or su (stock Debian has only su)
    if [ "$(id -u)" -eq 0 ]; then "$@"; return; fi
    if have sudo; then sudo "$@"; return; fi
    if have doas; then doas "$@"; return; fi
    local cmd=""
    printf -v cmd '%q ' "$@"
    if have su && { true </dev/tty; } 2>/dev/null; then
        note "sudo is not installed, so this uses su: enter the root password"
        su root -s /bin/bash -c "$cmd"
        return
    fi
    if have su; then warn "this needs root, and su needs a terminal to ask for the password. Run it as root:"
    else warn "this needs root, and none of sudo, doas or su is available. Run it as root:"; fi
    note "$*"
    return 1
}

run_py() { (cd "$PREFIX" && PYTHONPATH="$PREFIX" "$PY" -m touchpadplus "$@"); }

# ---- the system we are on ---------------------------------------------------------------------------
detect_system() {
    local id="" like=""
    if [ -r /etc/os-release ]; then
        # shellcheck disable=SC1091
        eval "$(. /etc/os-release; printf 'id=%q like=%q OS_NAME=%q' "${ID:-}" "${ID_LIKE:-}" "${PRETTY_NAME:-Linux}")"
    fi
    case " $id $like " in
        *" debian "*|*" ubuntu "*) PM=apt ;;
        *" fedora "*|*" rhel "*|*" centos "*) PM=dnf ;;
        *" arch "*) PM=pacman ;;
        *" suse "*|*" opensuse "*) PM=zypper ;;
    esac
    if [ -z "$PM" ]; then
        local c
        for c in apt-get:apt dnf:dnf pacman:pacman zypper:zypper; do
            if have "${c%%:*}"; then PM="${c##*:}"; break; fi
        done
    fi
    if [ -e /run/ostree-booted ]; then PM="ostree"; fi
}

pkgs_for() {  # package names for one capability on this system's package manager
    case "$PM:$1" in
        apt:python)    echo "python3" ;;
        dnf:python|zypper:python) echo "python3" ;;
        pacman:python) echo "python" ;;
        apt:gui)       echo "python3-gi gir1.2-gtk-4.0 gir1.2-adw-1" ;;
        dnf:gui)       echo "python3-gobject gtk4 libadwaita" ;;
        pacman:gui)    echo "python-gobject gtk4 libadwaita" ;;
        zypper:gui)    echo "python3-gobject python3-gobject-Gdk typelib-1_0-Gtk-4_0 typelib-1_0-Adw-1" ;;
        apt:gdbus)     echo "libglib2.0-bin" ;;
        dnf:gdbus|pacman:gdbus) echo "glib2" ;;
        zypper:gdbus)  echo "glib2-tools" ;;
        *:wpctl)       echo "wireplumber" ;;
        pacman:pactl)  echo "libpulse" ;;
        *:pactl)       echo "pulseaudio-utils" ;;
    esac
}

pm_install() {  # pm_install <packages>: the package manager's output goes to a log, which is shown if it fails
    local log rc=0
    log="$(mktemp "${TMPDIR:-/tmp}/touchpadplus-packages.XXXXXX")"
    case "$PM" in
        apt)
            # Fresh installs often have empty package lists; update them and try once more before giving up.
            as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" >"$log" 2>&1 \
                || { as_root apt-get update -qq >>"$log" 2>&1 \
                     && as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" >>"$log" 2>&1; } || rc=$? ;;
        dnf)    as_root dnf install -y -q "$@" >"$log" 2>&1 || rc=$? ;;
        pacman) as_root pacman -S --needed --noconfirm "$@" >"$log" 2>&1 || rc=$? ;;
        zypper) as_root zypper --non-interactive -q install "$@" >"$log" 2>&1 || rc=$? ;;
        *)      rc=1 ;;
    esac
    if [ "$rc" -ne 0 ]; then
        tail -n 12 "$log" | sed 's/^/      /' >&2
        note "the complete output is in $log"
        return 1
    fi
    rm -f "$log"
}

find_python() {
    local c p
    PY=""
    for c in /usr/bin/python3 python3 python3.13 python3.12 python3.11 python3.10 python3.9; do
        p="$(command -v "$c" 2>/dev/null)" || continue
        if "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then PY="$p"; return 0; fi
    done
    return 1
}

probe_gui() {  # sets GUI_STATE (ok | old | missing), GUI_INFO (what is installed) and GUI_NEED (what is required)
    GUI_STATE=missing; GUI_INFO=""; GUI_NEED=""
    [ -n "$PY" ] || return 1
    local out rc=0
    out="$(PYTHONPATH="$HERE" "$PY" - 2>/dev/null <<'PYEOF2'
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw
from touchpadplus.compat import MIN_ADW, MIN_GTK
gtk = (Gtk.get_major_version(), Gtk.get_minor_version())
adw = (Adw.get_major_version(), Adw.get_minor_version())
print("GTK %d.%d, libadwaita %d.%d|GTK %d.%d and libadwaita %d.%d" % (gtk + adw + MIN_GTK + MIN_ADW))
raise SystemExit(0 if gtk >= MIN_GTK and adw >= MIN_ADW else 3)
PYEOF2
    )" || rc=$?
    GUI_INFO="${out%%|*}"; GUI_NEED="${out#*|}"
    case "$rc" in 0) GUI_STATE=ok ;; 3) GUI_STATE=old ;; *) GUI_STATE=missing; GUI_INFO=""; GUI_NEED="" ;; esac
    [ "$GUI_STATE" = ok ]
}

# ---- 1. dependencies --------------------------------------------------------------------------------
# Two groups, installed one after the other: what the gestures need, and the libraries for the settings window.
# If the second is not available on this system, that must not stop the first from being installed.
core_pkgs=(); core_why=(); gui_pkgs=()
need_core() {  # need_core <capability> <what it is for>
    local -a names=()
    read -r -a names <<<"$(pkgs_for "$1")"
    core_pkgs+=("${names[@]+"${names[@]}"}")
    core_why+=("$2")
}
list() { local out="" x; for x in "$@"; do out="${out:+$out, }$x"; done; printf '%s' "$out"; }

install_dependencies() {
    step "1/5  Dependencies"
    core_pkgs=(); core_why=(); gui_pkgs=()
    find_python || need_core python "Python $MIN_PYTHON or newer"
    have gdbus || need_core gdbus "gdbus (media seek and brightness)"
    if ! have wpctl && ! have pactl; then
        if pgrep -x pipewire >/dev/null 2>&1; then need_core wpctl "wpctl (volume)"; else need_core pactl "pactl (volume)"; fi
    fi
    local -a missing=()
    if [ "${#core_why[@]}" -gt 0 ]; then missing=("${core_why[@]}"); fi
    if ! probe_gui && [ "$GUI_STATE" = missing ]; then
        read -r -a gui_pkgs <<<"$(pkgs_for gui)"
        if [ "${#gui_pkgs[@]}" -gt 0 ]; then missing+=("GTK 4 and libadwaita (settings window)"); fi
    fi

    if [ "${#missing[@]}" -gt 0 ]; then
        if [ "$DO_DEPS" = 0 ]; then
            warn "missing: $(list "${missing[@]}") (not installing, --no-deps)"
        elif [ -z "$PM" ] || [ "$PM" = ostree ]; then
            warn "missing: $(list "${missing[@]}")"
            if [ "$PM" = ostree ]; then note "This is an image-based system: add the packages with rpm-ostree, then run this again."
            else note "Install them with your package manager, then run this again."; fi
        else
            note "Missing: $(list "${missing[@]}")"
            note "Packages ($PM, asks for your password): $(list ${core_pkgs[@]+"${core_pkgs[@]}"} ${gui_pkgs[@]+"${gui_pkgs[@]}"})"
            if ask "Install them?"; then
                if [ "${#core_pkgs[@]}" -gt 0 ]; then
                    note "installing, this can take a minute..."
                    pm_install "${core_pkgs[@]}" || warn "could not install all of: ${core_pkgs[*]}; continuing with what is there"
                fi
                if [ "${#gui_pkgs[@]}" -gt 0 ]; then
                    note "installing the settings window libraries..."
                    pm_install "${gui_pkgs[@]}" || warn "could not install the settings window libraries; the gestures work without them"
                fi
            else
                warn "skipped; some features may not work"
            fi
        fi
    fi

    find_python || die "Python $MIN_PYTHON or newer is required and was not found."
    ok "Python $("$PY" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])') ($PY)"
    if have gdbus; then ok "gdbus"; else warn "gdbus is missing: media seek and brightness need it"; fi
    if have wpctl; then ok "volume control (wpctl)"; elif have pactl; then ok "volume control (pactl)"
    else warn "no volume control found (wpctl or pactl)"; fi
    if probe_gui; then ok "settings window libraries ($GUI_INFO)"
    elif [ "$GUI_STATE" = old ]; then warn "settings window not available: $GUI_INFO is too old, it needs $GUI_NEED"
    else warn "settings window libraries are missing (GTK 4 and libadwaita)"; fi
}

# ---- 2. the app -------------------------------------------------------------------------------------
copy_app() {
    step "2/5  The app"
    if [ "$LINK" = 1 ]; then
        PREFIX="$HERE"
        ok "using $HERE in place (--link)"
    elif [ "$HERE" = "$PREFIX" ]; then
        ok "already in $PREFIX"
    else
        case "$PREFIX" in ""|/) die "refusing to install into '$PREFIX'" ;; esac
        mkdir -p "$PREFIX"
        local d
        for d in touchpadplus bin packaging gnome-extension assets; do
            rm -rf "${PREFIX:?}/$d"
            cp -R "$HERE/$d" "$PREFIX/$d"
        done
        cp "$HERE/install.sh" "$HERE/config.example.toml" "$PREFIX/"
        if [ -f "$HERE/README.md" ]; then cp "$HERE/README.md" "$PREFIX/"; fi
        : > "$PREFIX/.installed-by-touchpadplus"
        find "$PREFIX" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
        ok "copied to $PREFIX"
    fi

    mkdir -p "$BIN_DIR"
    local name
    for name in touchpadplus touchpadplus-gui; do
        [ "$name" = touchpadplus-gui ] && [ "$GUI_STATE" != ok ] && continue
        rm -f "$BIN_DIR/$name"   # an older install left symlinks here: writing through one would edit the original
        printf '#!/bin/sh\n# written by the TouchPad+ installer\nexec %s %s "$@"\n' "$(shq "$PY")" "$(shq "$PREFIX/bin/$name")" \
            > "$BIN_DIR/$name"
        chmod 755 "$BIN_DIR/$name"
    done
    rm -f "$BIN_DIR/touchpadplus-uninstall"
    printf '#!/bin/sh\nexec bash %s --uninstall "$@"\n' "$(shq "$PREFIX/install.sh")" > "$BIN_DIR/touchpadplus-uninstall"
    chmod 755 "$BIN_DIR/touchpadplus-uninstall"
    ok "commands in $BIN_DIR: touchpadplus, $([ "$GUI_STATE" = ok ] && echo 'touchpadplus-gui, ')touchpadplus-uninstall"

    rm -f "$APPS_DIR/touchpadplus.desktop"   # the name older versions used
    if [ "$GUI_STATE" = ok ]; then
        mkdir -p "$APPS_DIR" "$ICON_DIR"
        cp "$PREFIX/assets/$APP_ID.svg" "$ICON_DIR/$APP_ID.svg"
        cat > "$APPS_DIR/$APP_ID.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=TouchPad+
Comment=Edge-slide touchpad gestures: volume, brightness, media seek
Exec="$BIN_DIR/touchpadplus-gui"
Icon=$APP_ID
Terminal=false
Categories=Settings;HardwareSettings;
Keywords=touchpad;gesture;volume;brightness;
StartupWMClass=$APP_ID
StartupNotify=true
DESKTOP
        have update-desktop-database && update-desktop-database "$APPS_DIR" 2>/dev/null || true
        have gtk-update-icon-cache && gtk-update-icon-cache -q -t "$DATA_HOME/icons/hicolor" 2>/dev/null || true
        ok "'TouchPad+' added to your app menu"
    else
        mkdir -p "$HOME/.config/touchpadplus"
        if [ ! -e "$HOME/.config/touchpadplus/config.toml" ]; then
            cp "$PREFIX/config.example.toml" "$HOME/.config/touchpadplus/config.toml"
        fi
        note "No settings window here, so the settings are a text file: ~/.config/touchpadplus/config.toml"
    fi
}

# ---- 3. touchpad access (root) ----------------------------------------------------------------------
system_access() {
    step "3/5  Touchpad access"
    if [ "$DO_SYSTEM" = 0 ]; then warn "skipped (--no-system)"; return; fi
    if cmp -s "$PREFIX/packaging/70-touchpadplus.rules" /etc/udev/rules.d/70-touchpadplus.rules 2>/dev/null \
        && [ -f /etc/modules-load.d/touchpadplus.conf ] && [ -w /dev/uinput ]; then
        ok "already set up"
        return
    fi
    note "Adds a udev rule so you, logged in at this machine, can read the touchpad and create the virtual"
    note "touchpad that pointer lock uses, and loads the uinput module at boot. Needs your password."
    if as_root bash "$PREFIX/packaging/setup-system.sh" >/dev/null; then
        ok "touchpad access configured"
    else
        warn "could not set it up. Run this yourself, then run the installer again:"
        note "sudo bash $(shq "$PREFIX/packaging/setup-system.sh")"
    fi
}

# ---- 4. background service --------------------------------------------------------------------------
background_service() {
    step "4/5  Background service"
    if [ "$DO_SERVICE" = 0 ]; then warn "skipped (--no-service)"; return; fi
    if ! have systemctl; then warn "no systemd here: start it yourself with 'touchpadplus'"; return; fi
    local out
    if out="$(run_py setup service 2>&1)"; then ok "$out"; else warn "$out"; fi
}

# ---- 5. glass blur (GNOME) --------------------------------------------------------------------------
glass_blur() {
    step "5/5  Glass blur"
    if [ "$DO_EXT" = 0 ]; then warn "skipped (--no-extension)"; return; fi
    if [ "$GUI_STATE" != ok ]; then note "skipped: there is no settings window to blur"; return; fi
    have gnome-shell || { note "GNOME only, not used on this desktop"; return; }
    note "A tiny GNOME Shell extension that blurs the desktop behind the TouchPad+ window, and nothing else."
    if ask "Install it?"; then
        local out
        if out="$(run_py setup extension 2>&1)"; then ok "$out"; else warn "$out"; fi
    else
        note "skipped; you can add it later from Appearance in the settings window"
    fi
}

# ---- the report -------------------------------------------------------------------------------------
report() {
    step "Check"
    run_py doctor || true
    printf '\n'
    case ":$PATH:" in *":$BIN_DIR:"*) ;; *) note "Add $BIN_DIR to your PATH to run the commands from a terminal; the app menu entry works as is." ;; esac
    if [ "$GUI_STATE" = ok ]; then printf '%sOpen "TouchPad+" from your app menu to choose what each edge does.%s\n' "$B" "$N"
    else printf '%sEdit ~/.config/touchpadplus/config.toml to choose what each edge does.%s\n' "$B" "$N"; fi
    printf 'Slide along the right edge of the touchpad for volume, the left for brightness, the bottom to seek.\n'
    printf 'If something is marked ! above:  touchpadplus doctor   shows what to do about it.\n'
}

do_install() {
    printf '%sTouchPad+ %s%s  ·  %s  ·  %s  ·  desktop: %s\n' "$B" "$VERSION" "$N" "$OS_NAME" "${PM:-no known package manager}" "${XDG_CURRENT_DESKTOP:-unknown}"
    install_dependencies
    copy_app
    system_access
    background_service
    glass_blur
    report
}

do_check() {
    find_python || die "Python $MIN_PYTHON or newer is required."
    [ -d "$PREFIX/touchpadplus" ] || PREFIX="$HERE"
    run_py doctor
}

do_uninstall() {
    printf '%sRemoving TouchPad+%s\n' "$B" "$N"
    find_python || true
    [ -d "$PREFIX/touchpadplus" ] || PREFIX="$HERE"
    if [ -n "$PY" ] && [ -d "$PREFIX/touchpadplus" ]; then
        if [ "$DO_SERVICE" = 1 ]; then run_py setup service --remove 2>&1 | sed 's/^/  ✓ /' || true; fi
        if [ "$DO_EXT" = 1 ]; then run_py setup extension --remove 2>&1 | sed 's/^/  ✓ /' || true; fi
    fi
    rm -f "$BIN_DIR/touchpadplus" "$BIN_DIR/touchpadplus-gui" "$BIN_DIR/touchpadplus-uninstall" \
          "$APPS_DIR/$APP_ID.desktop" "$APPS_DIR/touchpadplus.desktop" "$ICON_DIR/$APP_ID.svg"
    have update-desktop-database && update-desktop-database "$APPS_DIR" 2>/dev/null || true
    ok "commands and menu entry removed"
    if [ "$DO_SYSTEM" = 1 ] && { [ -e /etc/udev/rules.d/70-touchpadplus.rules ] || [ -e /etc/modules-load.d/touchpadplus.conf ]; }; then
        if ask "Also remove the touchpad access rule (needs your password)?"; then
            if as_root bash "$PREFIX/packaging/setup-system.sh" --remove; then ok "touchpad access removed"
            else warn "run: sudo bash $(shq "$PREFIX/packaging/setup-system.sh") --remove"; fi
        fi
    fi
    if [ "$PURGE" = 1 ]; then rm -rf "$HOME/.config/touchpadplus"; ok "settings deleted"
    else note "Your settings are kept in ~/.config/touchpadplus (add --purge to delete them)."; fi
    # last, since this script may be running from inside it
    if [ -f "$PREFIX/.installed-by-touchpadplus" ]; then  # only ever a copy made by this installer, never a checkout
        rm -rf "${PREFIX:?}"
        ok "removed $PREFIX"
    fi
    printf '\n%sTouchPad+ is removed.%s\n' "$B" "$N"
    exit 0
}

# ---- go ---------------------------------------------------------------------------------------------
while [ $# -gt 0 ]; do
    case "$1" in
        -y|--yes) ASSUME_YES=1 ;;
        --no-deps) DO_DEPS=0 ;;
        --no-system) DO_SYSTEM=0 ;;
        --no-service) DO_SERVICE=0 ;;
        --no-extension) DO_EXT=0 ;;
        --link) LINK=1 ;;
        --check) ACTION=check ;;
        --uninstall) ACTION=uninstall ;;
        --purge) PURGE=1 ;;
        --allow-root) ALLOW_ROOT=1 ;;
        -h|--help) usage; exit 0 ;;
        --version) echo "$VERSION"; exit 0 ;;
        *) die "unknown option: $1  (see --help)" ;;
    esac
    shift
done

[ "$(uname -s)" = Linux ] || die "TouchPad+ is for Linux."
if [ "$(id -u)" -eq 0 ] && [ "$ALLOW_ROOT" = 0 ]; then
    die "Run this as your normal user, without sudo. It asks for your password itself when it needs it."
fi
[ -n "${HOME:-}" ] || die "HOME is not set."
detect_system
case "$ACTION" in
    install) do_install ;;
    check) do_check ;;
    uninstall) do_uninstall ;;
esac
