"""Glass appearance settings, and the optional GNOME Shell extension that blurs behind the window.

No GTK here, so it can be tested without a display.
"""
from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess

from . import compat

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUI_PATH = os.path.expanduser("~/.config/touchpadplus/gui.toml")
EXT_UUID = "touchpadplus-glass@touchpadplus"
EXT_SRC = os.path.join(PROJECT, "gnome-extension", EXT_UUID)
EXT_DST = os.path.expanduser(f"~/.local/share/gnome-shell/extensions/{EXT_UUID}")

DEFAULT_TRANSPARENCY = 55  # see-through, but frosted
DEFAULT_BLUR = 24          # px
MAX_BLUR = 60


def _clamp(value, lo, hi):
    return min(hi, max(lo, int(value)))


def load_settings(path=None):
    """{'transparency': int|None, 'blur': int|None}; None means "use the default"."""
    try:
        data = compat.load(path or GUI_PATH)
    except (OSError, compat.TOMLDecodeError):
        data = {}
    t, b = data.get("transparency"), data.get("blur")
    return {"transparency": _clamp(t, 0, 100) if isinstance(t, (int, float)) else None,
            "blur": _clamp(b, 0, MAX_BLUR) if isinstance(b, (int, float)) else None}


def save_settings(settings, path=None):
    path = path or GUI_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [f"{key} = {int(settings[key])}\n" for key in ("transparency", "blur") if settings.get(key) is not None]
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.writelines(lines)
    os.replace(tmp, path)  # atomic: the Shell extension never reads a half-written file


def effective_transparency(setting, blur_active):
    """What the window actually uses, or None for a solid window.

    Without the backdrop blur a see-through window is unreadable (whatever sits behind shows through
    sharp), so without it the window stays solid, whatever the slider says.
    """
    if not blur_active:
        return None
    return DEFAULT_TRANSPARENCY if setting is None else setting


def glass_css(transparency):
    """Opacity of the window tint and of the panes for a 0-100 transparency; None gives a solid window."""
    if transparency is None:
        return (".glass-body { background-color: @window_bg_color; }\n"
                "list.boxed-list, .pad { background-color: @card_bg_color; }\n")
    t = transparency / 100
    return (f".glass-body {{ background-color: alpha(@window_bg_color, {0.92 - 0.74 * t:.3f}); }}\n"
            f"list.boxed-list, .pad {{ background-color: alpha(@card_bg_color, {0.82 - 0.48 * t:.3f}); }}\n")


# gnome-shell's ExtensionState values we care about
_ENABLED, _ERROR, _OUT_OF_DATE = 1, 3, 4


def blur_state():
    """'active' | 'off' | 'error' | 'outdated' (the Shell knows it) | 'pending' (installed, needs a new login) |
    'missing' (can be installed) | 'unsupported' (not GNOME, or a GNOME version it was not made for)."""
    try:
        # Ask the Shell itself. The separate bus name "org.gnome.Shell.Extensions" is not always owned by the Shell, and
        # when it is not, D-Bus starts an unrelated process for it and the answer never comes.
        r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                            "--object-path", "/org/gnome/Shell", "--method",
                            "org.gnome.Shell.Extensions.GetExtensionInfo", EXT_UUID],
                           capture_output=True, text=True, timeout=3)
        m = re.search(r"'state': <([0-9.]+)>", r.stdout or "")
        if m:
            return {_ENABLED: "active", _ERROR: "error", _OUT_OF_DATE: "outdated"}.get(int(float(m.group(1))), "off")
    except (OSError, subprocess.TimeoutExpired):
        pass
    if os.path.isdir(EXT_DST):
        return "pending"
    return "missing" if shell_major() in supported_shells() else "unsupported"


@functools.lru_cache(maxsize=None)
def shell_major():
    """GNOME Shell's major version, or None when this is not a GNOME session machine."""
    try:
        r = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"(\d+)", r.stdout or "")
    return int(m.group(1)) if m else None


def supported_shells():
    """Major GNOME Shell versions the extension declares support for."""
    try:
        with open(os.path.join(EXT_SRC, "metadata.json")) as f:
            return [int(str(v).split(".")[0]) for v in json.load(f)["shell-version"]]
    except (OSError, ValueError, KeyError):
        return []


def _enabled_extensions():
    r = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                       capture_output=True, text=True, timeout=5)
    return re.findall(r"'([^']+)'", r.stdout or "")


def _set_enabled_extensions(uuids):
    subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions",
                    "[" + ", ".join(f"'{u}'" for u in uuids) + "]"], check=True, capture_output=True, timeout=5)


def install_extension():
    """Copy the extension into the user's extensions folder and enable it. Returns an error string or None."""
    try:
        os.makedirs(os.path.dirname(EXT_DST), exist_ok=True)
        shutil.copytree(EXT_SRC, EXT_DST, dirs_exist_ok=True)
        current = _enabled_extensions()
        if EXT_UUID not in current:
            _set_enabled_extensions(current + [EXT_UUID])
    except (OSError, subprocess.SubprocessError, shutil.Error) as e:
        return str(e)
    return None


def remove_extension():
    """Turn the extension off and delete it. Returns an error string or None."""
    try:
        current = _enabled_extensions()
        if EXT_UUID in current:
            _set_enabled_extensions([u for u in current if u != EXT_UUID])
        shutil.rmtree(EXT_DST, ignore_errors=True)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    return None
