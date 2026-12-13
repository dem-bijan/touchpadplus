"""`touchpadplus doctor` on Windows: checks each feature and says what to do about what is not ready."""
from __future__ import annotations

import collections
import platform
import sys

from .. import __version__, config

OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"
Result = collections.namedtuple("Result", "status label detail hint")
_SYMBOL = {OK: "+", WARN: "!", FAIL: "x", INFO: "-"}


def _r(status, label, detail, hint=""):
    return Result(status, label, detail, hint)


def check_windows():
    build = sys.getwindowsversion().build if sys.platform == "win32" else 0
    text = f"{platform.system()} {platform.release()} (build {build})"
    if build >= 22000:
        return _r(OK, "Windows", text)
    if build >= 10240:
        return _r(WARN, "Windows", text, "made for Windows 11; Windows 10 may work")
    return _r(FAIL, "Windows", text, "needs Windows 10 or 11")


def check_touchpad():
    from . import native
    pads = native.list_touchpads()
    if not pads:
        return _r(FAIL, "Touchpad", "no Precision Touchpad found",
                  "Settings > Bluetooth & devices > Touchpad should say 'Your PC has a precision touchpad'")
    name, vendor, product, handle = pads[0]
    label = f"{vendor:04X}:{product:04X}"
    try:
        reader = native.PtpReader(native.device_preparsed(handle))
    except (ValueError, OSError) as e:
        return _r(WARN, "Touchpad", f"{label}, but its report layout is not understood ({e})",
                  "please report this with the output of this command")
    return _r(OK, "Touchpad", f"{label}, {reader.slots} contacts, {reader.x_range[1]} x {reader.y_range[1]} units")


def check_volume():
    return _r(OK, "Volume", "uses the keyboard's volume keys, like the Fn row")


def check_brightness():
    from . import actions
    ok, out = actions.run_powershell(actions.BRIGHTNESS_GET_PS)
    if ok and out.strip().isdigit():
        return _r(OK, "Brightness", f"display control available, now {out.strip()}%")
    return _r(INFO, "Brightness", "this display has no brightness control",
              "normal for an external monitor; a laptop's own screen has one")


def check_media():
    from . import actions
    ok, out = actions.run_powershell(actions.SESSIONS_PS, timeout=20)
    if not ok:
        return _r(WARN, "Media seek", "Windows' media service did not answer", out.splitlines()[0] if out else "")
    playing = [line.split("|")[0] for line in out.splitlines() if line.endswith("|Playing")]
    if playing:
        return _r(OK, "Media seek", "ready, playing now: " + ", ".join(playing))
    return _r(OK, "Media seek", "ready (nothing is playing right now)")


def check_background():
    from . import autostart, instance
    running, auto = instance.is_running(), autostart.is_enabled()
    detail = ("running" if running else "not running") + (", starts at sign-in" if auto else ", does not start at sign-in")
    return _r(OK if running else WARN, "Background", detail,
              "" if running else "open TouchPad+ and turn on 'Run in the background'")


def check_window():
    try:
        import tkinter  # noqa: F401
    except ImportError as e:
        return _r(FAIL, "Settings window", f"unavailable ({e})")
    return _r(OK, "Settings window", "available")


CHECKS = (check_windows, check_touchpad, check_volume, check_brightness, check_media, check_background, check_window)


def run_checks(checks=CHECKS):
    results = []
    for fn in checks:
        try:
            results.append(fn())
        except Exception as e:  # a broken check must not hide the others
            results.append(_r(WARN, fn.__name__.replace("check_", "").capitalize(), f"check crashed: {e!r}"))
    return results


def render(results):
    lines = [f"TouchPad+ {__version__}: what works on this PC", ""]
    for res in results:
        lines.append(f"  {_SYMBOL[res.status]} {res.label:<16}{res.detail}")
        if res.hint:
            lines.append(f"    {'':<16}-> {res.hint}")
    bad = [r for r in results if r.status in (WARN, FAIL)]
    lines += ["", "Everything is ready." if not bad else
              f"{len(bad)} thing{'s' if len(bad) != 1 else ''} to look at (marked ! or x above).",
              f"Settings file: {config.DEFAULT_PATH}"]
    return "\n".join(lines)


def main(argv=None):
    results = run_checks()
    print(render(results))
    return 1 if any(r.status == FAIL for r in results) else 0
