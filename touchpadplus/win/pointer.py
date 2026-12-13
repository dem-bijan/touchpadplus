"""Freezing the pointer while an edge slide is in progress.

Windows gives a program no way to take the touchpad away from the system, so TouchPad+ pins the pointer instead:
while a slide is held it confines the cursor to the single pixel it is on, and lets go the moment the slide ends.
"""
from __future__ import annotations

import atexit
import time
from ctypes import wintypes as wt

from . import native

MAX_HOLD_SECONDS = 20   # a safety net: the pointer is never pinned for longer than this, whatever happens


class PointerFreeze:
    def __init__(self, clock=time.monotonic):
        self.clock, self.since = clock, None
        atexit.register(self.release)

    @property
    def held(self):
        return self.since is not None

    def hold(self):
        if self.since is not None:
            if self.clock() - self.since > MAX_HOLD_SECONDS:
                self.release()
            return
        user32, pos = native.api().user32, wt.POINT()
        if user32.GetCursorPos(native.ctypes.byref(pos)):
            box = wt.RECT(pos.x, pos.y, pos.x + 1, pos.y + 1)
            if user32.ClipCursor(native.ctypes.byref(box)):
                self.since = self.clock()

    def clear(self):
        """Lift any confinement, even one a copy of TouchPad+ that was force-quit left behind."""
        self.since = None
        native.api().user32.ClipCursor(None)

    def release(self):
        if self.since is not None:
            self.since = None
            native.api().user32.ClipCursor(None)
