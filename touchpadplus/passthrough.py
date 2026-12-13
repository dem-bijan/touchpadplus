"""Pointer lock: grab the physical touchpad and re-emit through a virtual one.

While an edge slide is in progress the touch is simply not forwarded, so the
compositor never sees it: no cursor movement, taps or scrolling.  Everything
else is forwarded unchanged.  If this process dies the kernel releases the grab
and removes the virtual device, so the real touchpad is never left dead.
"""
from __future__ import annotations

import fcntl
import os
import struct
import time

from .device import EVENT_FMT, _bits, _has_bit, _ioc, _name

EV_SYN, EV_KEY, EV_ABS = 0x00, 0x01, 0x03
SYN_REPORT = 0
ABS_X, ABS_Y = 0x00, 0x01
ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID = 0x2F, 0x35, 0x36, 0x39
BTN_TOUCH, BTN_TOOL_FINGER, BTN_TOOL_QUINTTAP = 0x14A, 0x145, 0x148
BTN_TOOL_DOUBLETAP, BTN_TOOL_TRIPLETAP, BTN_TOOL_QUADTAP = 0x14D, 0x14E, 0x14F
TOOL_BY_COUNT = {1: BTN_TOOL_FINGER, 2: BTN_TOOL_DOUBLETAP, 3: BTN_TOOL_TRIPLETAP,
                 4: BTN_TOOL_QUADTAP, 5: BTN_TOOL_QUINTTAP}
SYNTHESIZED_KEYS = {BTN_TOUCH, *TOOL_BY_COUNT.values()}  # we derive these from the touch set

EVIOCGRAB = _ioc(0x90, 4, "E", 1)
UI_DEV_CREATE, UI_DEV_DESTROY = _ioc(1, 0, "U", 0), _ioc(2, 0, "U", 0)
UI_DEV_SETUP = _ioc(3, 92, "U", 1)
UI_ABS_SETUP = _ioc(4, 28, "U", 1)
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_PROPBIT = (_ioc(n, 4, "U", 1) for n in (100, 101, 110))

VIRTUAL_NAME = "TouchPad+ virtual touchpad"


def _absinfo_full(fd, code):
    buf = bytearray(24)
    fcntl.ioctl(fd, _ioc(0x40 + code, 24), buf)
    return struct.unpack("6i", buf)  # value, min, max, fuzz, flat, resolution


class VirtualPad:
    """A uinput clone of a physical touchpad (same axes, buttons, properties and USB/bus ID)."""

    def __init__(self, src_fd, path="/dev/uinput"):
        self.src_fd = src_fd
        self.fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)  # PermissionError if not set up
        try:
            self._create()
        except Exception:
            os.close(self.fd)
            raise

    def _create(self):
        s, fd = self.src_fd, self.fd
        ev = _bits(s, 0x20)
        keys = _bits(s, 0x20 + EV_KEY)
        abs_ = _bits(s, 0x20 + EV_ABS)
        props = _bits(s, 0x09)
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_ABS)
        for code in range(len(keys) * 8):
            if _has_bit(keys, code):
                fcntl.ioctl(fd, UI_SET_KEYBIT, code)
        for code in range(len(abs_) * 8):
            if _has_bit(abs_, code):
                value, mn, mx, fuzz, flat, res = _absinfo_full(s, code)
                fcntl.ioctl(fd, UI_ABS_SETUP, struct.pack("H2x6i", code, value, mn, mx, fuzz, flat, res))
        for p in range(len(props) * 8):
            if _has_bit(props, p):
                fcntl.ioctl(fd, UI_SET_PROPBIT, p)
        ident = bytearray(8)
        fcntl.ioctl(s, _ioc(0x02, 8), ident)
        bus, vendor, product, version = struct.unpack("4H", ident)
        fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("4H80sI", bus, vendor, product, version,
                                                   VIRTUAL_NAME.encode(), 0))
        fcntl.ioctl(fd, UI_DEV_CREATE)
        self.created = True

    def grab(self, on=True):
        fcntl.ioctl(self.src_fd, EVIOCGRAB, 1 if on else 0)

    def emit(self, events):
        """events: list of (type, code, value); written in one syscall."""
        if events:
            os.write(self.fd, b"".join(struct.pack(EVENT_FMT, 0, 0, t, c, v) for t, c, v in events))

    def close(self):
        try:
            self.grab(False)
        except OSError:
            pass
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        except OSError:
            pass
        os.close(self.fd)


class Forwarder:
    """Turns "the set of touches that should be visible" into minimal MT-protocol-B events."""

    def __init__(self, emit):
        self.emit = emit          # callable(list[(type, code, value)])
        self.shown = {}           # slot -> (x, y) currently visible downstream
        self.next_id = 1
        self.tool = 0             # current BTN_TOOL_* code downstream
        self.touching = False
        self.xy = (None, None)    # last ABS_X / ABS_Y sent

    def apply(self, target):
        """target: {slot: (x, y)} that downstream should see now."""
        out = []
        slot_now = None

        def at(slot):
            nonlocal slot_now
            if slot_now != slot:
                out.append((EV_ABS, ABS_MT_SLOT, slot))
                slot_now = slot

        for slot in sorted(set(self.shown) - set(target)):
            at(slot)
            out.append((EV_ABS, ABS_MT_TRACKING_ID, -1))
        for slot in sorted(target):
            x, y = target[slot]
            old = self.shown.get(slot)
            if old is None:
                at(slot)
                out.append((EV_ABS, ABS_MT_TRACKING_ID, self.next_id))
                self.next_id = self.next_id % 65000 + 1
                out += [(EV_ABS, ABS_MT_POSITION_X, x), (EV_ABS, ABS_MT_POSITION_Y, y)]
            else:
                if x != old[0]:
                    at(slot)
                    out.append((EV_ABS, ABS_MT_POSITION_X, x))
                if y != old[1]:
                    at(slot)
                    out.append((EV_ABS, ABS_MT_POSITION_Y, y))
        self.shown = dict(target)

        touching = bool(target)
        if touching != self.touching:
            out.append((EV_KEY, BTN_TOUCH, int(touching)))
            self.touching = touching
        tool = TOOL_BY_COUNT.get(min(len(target), 5), 0)
        if tool != self.tool:
            if self.tool:
                out.append((EV_KEY, self.tool, 0))
            if tool:
                out.append((EV_KEY, tool, 1))
            self.tool = tool
        if target:
            first = target[min(target)]
            if first != self.xy:
                if first[0] != self.xy[0]:
                    out.append((EV_ABS, ABS_X, first[0]))
                if first[1] != self.xy[1]:
                    out.append((EV_ABS, ABS_Y, first[1]))
                self.xy = first
        if out:
            out.append((EV_SYN, SYN_REPORT, 0))
            self.emit(out)

    def key(self, code, value):
        self.emit([(EV_KEY, code, value), (EV_SYN, SYN_REPORT, 0)])


def open_lock(src_fd):
    """Create the virtual pad and grab the physical one. Returns (VirtualPad, Forwarder)."""
    vp = VirtualPad(src_fd)
    try:
        time.sleep(0.3)  # let the compositor pick up the new device before the old one goes quiet
        vp.grab(True)
    except Exception:
        vp.close()
        raise
    return vp, Forwarder(vp.emit)
