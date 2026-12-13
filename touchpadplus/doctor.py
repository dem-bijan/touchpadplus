"""`touchpadplus doctor`: checks every feature on this machine and says what to do about what is not ready."""
from __future__ import annotations

import collections
import os
import re
import shutil
import subprocess
import sys

from . import __version__, actions, compat, device, glass, service

MIN_PYTHON = (3, 9)

OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"
Result = collections.namedtuple("Result", "status label detail hint")


def _r(status, label, detail, hint=""):
    return Result(status, label, detail, hint)


def check_python():
    v = sys.version_info
    text = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) < MIN_PYTHON:
        return _r(FAIL, "Python", text, f"needs {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer")
    return _r(OK, "Python", text)


def check_touchpad():
    try:
        pad = device.Touchpad()
    except device.NoTouchpad as e:
        return _r(FAIL, "Touchpad", str(e), "run the installer again" if e.denied else "")
    except OSError as e:
        return _r(FAIL, "Touchpad", str(e))
    try:
        return _r(OK, "Touchpad", f"{pad.name} ({pad.path})")
    finally:
        pad.close()


def check_pointer_lock():
    node = "/dev/uinput"
    if not os.path.exists(node):
        return _r(WARN, "Pointer lock", "the uinput kernel module is not loaded",
                  "sudo modprobe uinput  (the installer makes this permanent)")
    if not os.access(node, os.W_OK):
        return _r(WARN, "Pointer lock", f"no permission to write {node}",
                  "run the installer again, or: sudo bash packaging/setup-system.sh")
    return _r(OK, "Pointer lock", f"{node} is writable")


def check_volume():
    if shutil.which("wpctl"):
        r = actions._run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@", quiet=True)
        m = actions._ok(r) and re.search(r"([0-9]+(?:\.[0-9]+)?)", r.stdout)
        if m:
            return _r(OK, "Volume", f"wpctl, now {round(float(m.group(1)) * 100)}%")
    if shutil.which("pactl"):
        r = actions._run("pactl", "get-sink-volume", "@DEFAULT_SINK@", quiet=True)
        m = actions._ok(r) and re.search(r"(\d+)%", r.stdout)
        if m:
            return _r(OK, "Volume", f"pactl, now {m.group(1)}%")
    return _r(WARN, "Volume", "no working audio control",
              "install wireplumber (wpctl) or pulseaudio-utils (pactl), and check that a sound server is running")


def check_brightness():
    r = actions._run("gdbus", "call", *actions._POWER, "--method", "org.freedesktop.DBus.Properties.Get",
                     actions._SCREEN, "Brightness", quiet=True)
    m = actions._ok(r) and re.search(r"(-?\d+)", r.stdout)
    if m and int(m.group(1)) >= 0:
        return _r(OK, "Brightness", f"GNOME power service, now {m.group(1)}%")
    found = actions.backlight()
    if found:
        name, cur, top = found
        # write the current value back: changes nothing, but proves the permission is there
        r = actions._run("gdbus", "call", "--system", "--dest", "org.freedesktop.login1",
                         "--object-path", "/org/freedesktop/login1/session/auto",
                         "--method", "org.freedesktop.login1.Session.SetBrightness", "backlight", name, str(cur),
                         quiet=True)
        if actions._ok(r):
            return _r(OK, "Brightness", f"login manager on {name}, now {round(cur * 100 / top)}%")
    if shutil.which("brightnessctl"):
        r = actions._run("brightnessctl", "-m", quiet=True)
        if actions._ok(r):
            return _r(OK, "Brightness", "brightnessctl")
    if not found:
        return _r(WARN, "Brightness", "no screen backlight found (a desktop PC?)", "the brightness edge will do nothing")
    return _r(WARN, "Brightness", f"backlight {found[0]} found but cannot be changed",
              "needs a systemd login session, or install brightnessctl")


def check_media():
    if not shutil.which("gdbus"):
        return _r(WARN, "Media seek", "gdbus not found", "install glib2 tools (libglib2.0-bin / glib2)")
    r = actions._run("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                     "--object-path", "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.ListNames",
                     quiet=True)
    if not actions._ok(r):
        return _r(WARN, "Media seek", "cannot reach the desktop session bus",
                  "run it from inside your desktop session, not over ssh")
    playing = actions._playing_players()
    names = ", ".join(n.replace("org.mpris.MediaPlayer2.", "").split(".instance")[0] for n in playing)
    return _r(OK, "Media seek", f"ready, playing now: {names}" if playing else "ready, nothing is playing right now")


_GUI_PROBE = (
    "import gi\n"
    "gi.require_version('Gtk', '4.0'); gi.require_version('Adw', '1')\n"
    "from gi.repository import Gtk, Adw\n"
    "print(Gtk.get_major_version(), Gtk.get_minor_version(), Adw.get_major_version(), Adw.get_minor_version())\n"
)


def check_gui():
    env = compat.sanitize_snap_env(dict(os.environ))
    try:
        r = subprocess.run([sys.executable, "-c", _GUI_PROBE], capture_output=True, text=True, timeout=20, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return _r(WARN, "Settings window", f"could not test it: {e}")
    if r.returncode == 0:
        gtk_major, gtk_minor, adw_major, adw_minor = (int(x) for x in r.stdout.split())
        text = f"GTK {gtk_major}.{gtk_minor}, libadwaita {adw_major}.{adw_minor}"
        if (gtk_major, gtk_minor) < compat.MIN_GTK or (adw_major, adw_minor) < compat.MIN_ADW:
            return _r(WARN, "Settings window", f"{text}, too old",
                      f"needs GTK {compat.MIN_GTK[0]}.{compat.MIN_GTK[1]}+ and libadwaita {compat.MIN_ADW[0]}.{compat.MIN_ADW[1]}+; "
                      "the gestures work, edit ~/.config/touchpadplus/config.toml")
        return _r(OK, "Settings window", text)
    err = (r.stderr or "").strip()
    if "No module named 'gi'" in err:
        hint = "install PyGObject (python3-gi / python3-gobject)"
    elif "Namespace" in err and "not available" in err:
        hint = "install the GTK 4 and libadwaita typelibs (gir1.2-gtk-4.0, gir1.2-adw-1 / gtk4, libadwaita)"
    else:
        hint = err.splitlines()[-1] if err else f"exit status {r.returncode}"
    return _r(WARN, "Settings window", "GTK 4 / libadwaita not usable", hint)


def check_service():
    if not service.available():
        return _r(INFO, "Background", "no systemd user session in this shell")
    if not os.path.exists(service.unit_path()):
        return _r(WARN, "Background", "service not installed", "run the installer, or turn it on in the settings window")
    if service.is_active():
        return _r(OK, "Background", "running" + (", starts at login" if service.is_enabled() else ""))
    return _r(WARN, "Background", "installed but not running",
              "systemctl --user status touchpadplus   (and: journalctl --user -u touchpadplus -n 20)")


def check_glass():
    major = glass.shell_major()
    if major is None:
        return _r(INFO, "Glass blur", "GNOME only, not used here")
    if major not in glass.supported_shells():
        return _r(INFO, "Glass blur", f"GNOME Shell {major} is not supported yet, the window stays solid")
    state = glass.blur_state()
    if state == "active":
        return _r(OK, "Glass blur", "on")
    detail, hint = {
        "pending": ("installed, not loaded yet", "log out and back in once"),
        "missing": ("optional, not installed", "install it from Appearance in the settings window"),
        "off": ("installed but turned off", "turn it on in the Extensions app"),
        "error": ("failed to load", "see the Extensions app, or: journalctl --user -b | grep touchpadplus-glass"),
        "outdated": ("not made for this GNOME version", ""),
        "unsupported": ("not available on this desktop, the window stays solid", ""),
    }[state]
    return _r(INFO if state in ("pending", "missing", "unsupported") else WARN, "Glass blur", detail, hint)


CHECKS = (check_python, check_touchpad, check_pointer_lock, check_volume, check_brightness, check_media,
          check_gui, check_service, check_glass)

_SYMBOL = {OK: "✓", WARN: "!", FAIL: "✗", INFO: "○"}
_COLOR = {OK: "32", WARN: "33", FAIL: "31", INFO: "2"}


def run_checks(checks=CHECKS):
    results = []
    for fn in checks:
        try:
            results.append(fn())
        except Exception as e:  # a broken check must not hide the others
            results.append(_r(WARN, fn.__name__.replace("check_", "").replace("_", " ").capitalize(),
                              f"check crashed: {e}"))
    return results


def render(results, color=False):
    def paint(status, text):
        return f"\033[{_COLOR[status]}m{text}\033[0m" if color else text

    lines = [f"TouchPad+ {__version__}: what works on this machine", ""]
    for res in results:
        lines.append(f"  {paint(res.status, _SYMBOL[res.status])} {res.label:<16}{res.detail}")
        if res.hint:
            lines.append(f"    {'':<16}{paint(INFO, '→ ' + res.hint)}")
    bad = [r for r in results if r.status in (WARN, FAIL)]
    lines.append("")
    lines.append("Everything is ready." if not bad else
                 f"{len(bad)} thing{'s' if len(bad) != 1 else ''} to look at (marked ! or ✗ above).")
    return "\n".join(lines)


def main(argv=None):
    results = run_checks()
    print(render(results, color=sys.stdout.isatty()))
    return 1 if any(r.status == FAIL for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
