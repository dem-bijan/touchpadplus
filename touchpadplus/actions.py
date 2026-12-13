"""System actions: volume, brightness, media seek.

Each of volume and brightness tries the backends that exist on the machine, in order, and remembers the
one that worked, so the same code runs on GNOME, KDE and the rest, with PipeWire or PulseAudio.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import traceback


def _log(msg):
    print(f"touchpadplus: {msg}", file=sys.stderr, flush=True)


def _run(*cmd, timeout=2, quiet=False):
    """Run a command; returns the CompletedProcess, or None if it could not run at all."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        if not quiet:
            _log(f"{cmd[0]} failed: {e}")
        return None
    if r.returncode and not quiet:
        _log(f"{cmd[0]} exited {r.returncode}: {(r.stderr or r.stdout).strip()[:200]}")
    return r


def _ok(r):
    return r is not None and r.returncode == 0


class _Chain:
    """Tries backends in order until one succeeds, and prefers the last one that worked."""

    def __init__(self, label, *backends):
        self.label, self.backends, self.good, self.warned = label, backends, None, False

    def __call__(self, units):
        order = ([self.good] if self.good else []) + [b for b in self.backends if b is not self.good]
        for backend in order:
            if backend(units):
                self.good, self.warned = backend, False
                return True
        self.good = None
        if not self.warned:  # once per outage, not once per slide step
            self.warned = True
            _log(f"no working {self.label} backend (tried {', '.join(b.__name__.split('_')[-1] for b in order)})")
        return False


# ---- volume -------------------------------------------------------------------------------------------

def _volume_wpctl(units):
    if not shutil.which("wpctl"):
        return False
    sink = "@DEFAULT_AUDIO_SINK@"
    if units > 0:  # raising the volume of a muted sink should unmute it, like the keyboard keys do
        _run("wpctl", "set-mute", sink, "0", quiet=True)
    sign = "+" if units > 0 else "-"
    return _ok(_run("wpctl", "set-volume", "-l", "1.0", sink, f"{abs(units)}%{sign}", quiet=True))


def _volume_pactl(units):
    """PulseAudio, and PipeWire's pulse layer. pactl cannot clamp, so read, add, set."""
    if not shutil.which("pactl"):
        return False
    sink = "@DEFAULT_SINK@"
    r = _run("pactl", "get-sink-volume", sink, quiet=True)
    m = _ok(r) and re.search(r"(\d+)%", r.stdout)
    if not m:
        return False
    if units > 0:
        _run("pactl", "set-sink-mute", sink, "0", quiet=True)
    return _ok(_run("pactl", "set-sink-volume", sink, f"{max(0, min(100, int(m.group(1)) + units))}%", quiet=True))


volume = _Chain("volume", _volume_wpctl, _volume_pactl)


# ---- brightness ---------------------------------------------------------------------------------------

_POWER = ("--session", "--dest", "org.gnome.SettingsDaemon.Power",
          "--object-path", "/org/gnome/SettingsDaemon/Power")
_SCREEN = "org.gnome.SettingsDaemon.Power.Screen"


def _brightness_gnome(units):
    """GNOME's own power service: read-modify-write of Screen.Brightness (0..100); it also shows the OSD."""
    r = _run("gdbus", "call", *_POWER, "--method", "org.freedesktop.DBus.Properties.Get", _SCREEN, "Brightness",
             quiet=True)
    m = _ok(r) and re.search(r"(-?\d+)", r.stdout)
    if not m or int(m.group(1)) < 0:  # -1: no backlight (a desktop PC)
        return False
    new = max(1, min(100, int(m.group(1)) + units))
    return _ok(_run("gdbus", "call", *_POWER, "--method", "org.freedesktop.DBus.Properties.Set", _SCREEN,
                    "Brightness", f"<int32 {new}>", quiet=True))


BACKLIGHT_DIR = "/sys/class/backlight"
_BACKLIGHT_RANK = {"firmware": 0, "platform": 1, "raw": 2}  # the order desktops prefer them in


def backlight():
    """(name, current, maximum) of the best backlight device, or None."""
    best = None
    try:
        names = sorted(os.listdir(BACKLIGHT_DIR))
    except OSError:
        return None
    for name in names:
        base = os.path.join(BACKLIGHT_DIR, name)
        try:
            with open(os.path.join(base, "type")) as f:
                kind = f.read().strip()
            with open(os.path.join(base, "brightness")) as f:
                cur = int(f.read())
            with open(os.path.join(base, "max_brightness")) as f:
                top = int(f.read())
        except (OSError, ValueError):
            continue
        rank = _BACKLIGHT_RANK.get(kind, 3)
        if top > 0 and (best is None or rank < best[0]):
            best = (rank, name, cur, top)
    return best[1:] if best else None


def _brightness_logind(units):
    """Any systemd desktop: the login manager lets the active session set the backlight, no root or group."""
    found = backlight()
    if not found:
        return False
    name, cur, top = found
    step = max(1, round(top * abs(units) / 100))
    target = max(max(1, top // 100), min(top, cur + (step if units > 0 else -step)))  # never fully dark
    if target == cur:
        return True
    return _ok(_run("gdbus", "call", "--system", "--dest", "org.freedesktop.login1",
                    "--object-path", "/org/freedesktop/login1/session/auto",
                    "--method", "org.freedesktop.login1.Session.SetBrightness", "backlight", name, str(target),
                    quiet=True))


def _brightness_brightnessctl(units):
    if not shutil.which("brightnessctl"):
        return False
    return _ok(_run("brightnessctl", "-q", "set", f"{abs(units)}%{'+' if units > 0 else '-'}", quiet=True))


brightness = _Chain("brightness", _brightness_gnome, _brightness_logind, _brightness_brightnessctl)


# ---- media seek ---------------------------------------------------------------------------------------

def _playing_players():
    r = _run("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
             "--object-path", "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.ListNames")
    if not r or r.returncode:
        return []
    out = []
    for name in re.findall(r"'(org\.mpris\.MediaPlayer2\.[^']+)'", r.stdout):
        s = _run("gdbus", "call", "--session", "--dest", name, "--object-path", "/org/mpris/MediaPlayer2",
                 "--method", "org.freedesktop.DBus.Properties.Get",
                 "org.mpris.MediaPlayer2.Player", "PlaybackStatus")
        if s and "Playing" in s.stdout:
            out.append(name)
    return out


def seek(units, **_):
    """Seek `units` seconds in every player that is currently Playing; no-op otherwise."""
    for name in _playing_players():
        _run("gdbus", "call", "--session", "--dest", name, "--object-path", "/org/mpris/MediaPlayer2",
             "--method", "org.mpris.MediaPlayer2.Player.Seek", "--", f"int64 {units * 1_000_000}")


ACTIONS = {"volume": volume, "brightness": brightness, "seek": seek}


class Dispatcher:
    """Runs actions on a worker thread, coalescing bursts per action."""

    def __init__(self, actions=None):
        self.actions = actions or ACTIONS
        self._pending = {}
        self._cv = threading.Condition()
        threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, action, units):
        with self._cv:
            self._pending[action] = self._pending.get(action, 0) + units
            self._cv.notify()

    def _loop(self):
        while True:
            with self._cv:
                while not self._pending:
                    self._cv.wait()
                action, units = self._pending.popitem()
            fn = self.actions.get(action)
            if units and fn:
                try:
                    fn(units)
                except Exception:  # never let one bad call kill the worker thread
                    _log(f"{action} action crashed:\n{traceback.format_exc()}")
