"""Entry point of the Windows build: the settings window by default, or the background copy, or diagnostics."""
from __future__ import annotations

import os
import sys

from .. import __version__

HELP = """TouchPad+ {v}

  TouchPad+.exe                 open the settings window
  TouchPad+.exe --background    run the gestures (what starts at sign-in); no window
  touchpadplus.exe doctor       check what works on this PC
  touchpadplus.exe --stop       stop the background copy
  touchpadplus.exe --version
"""


def _quiet_streams():
    """A windowless program has no console: give print() somewhere to go."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))


def main(argv=None):
    _quiet_streams()
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] in (["--version"], ["-V"]):
        print(f"touchpadplus {__version__}")
        return 0
    if argv[:1] in (["--help"], ["-h"]):
        print(HELP.format(v=__version__))
        return 0
    if argv[:1] == ["doctor"]:
        from .doctor import main as doctor
        return doctor(argv[1:])
    if argv[:1] == ["--stop"]:
        from . import instance
        print("stopped" if instance.stop() else "TouchPad+ was not running")
        return 0
    if argv[:1] == ["--background"]:
        from .background import run
        return run()
    from .gui import main as gui
    return gui()
