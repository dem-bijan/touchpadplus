"""Starting TouchPad+ at every sign-in: a value under the current user's Run key, which needs no administrator rights."""
from __future__ import annotations

import os
import subprocess
import sys

RUN_KEY, VALUE = r"Software\Microsoft\Windows\CurrentVersion\Run", "TouchPad+"
DETACHED, NO_WINDOW = 0x00000008, 0x08000000


def background_command():
    """The command that starts the background copy: the app itself when installed, this Python when run from source."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--background"]
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return [pythonw if os.path.exists(pythonw) else sys.executable, "-m", "touchpadplus.win", "--background"]


def _quote(parts):
    return " ".join(f'"{p}"' if " " in p else p for p in parts)


def is_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE)
            return True
    except OSError:
        return False


def set_enabled(on):
    import winreg
    # CreateKey opens the key and makes it first if a new profile has no Run key yet.
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, _quote(background_command()))
        else:
            try:
                winreg.DeleteValue(key, VALUE)
            except FileNotFoundError:
                pass


def start_now():
    subprocess.Popen(background_command(), creationflags=DETACHED | NO_WINDOW, close_fds=True)
