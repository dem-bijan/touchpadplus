"""What the settings window asks of Windows: is the background copy running, start it, stop it, which touchpad."""
from __future__ import annotations

from . import autostart, instance, native


class WindowsBackend:
    def running(self):
        return instance.is_running()

    def set_background(self, on):
        autostart.set_enabled(on)
        if on and not instance.is_running():
            autostart.start_now()
        elif not on:
            instance.stop()

    def touchpad_name(self):
        try:
            pads = native.list_touchpads()
        except OSError:
            return ""
        return f"touchpad {pads[0][1]:04X}:{pads[0][2]:04X}" if pads else ""
