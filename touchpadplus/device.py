"""Read a touchpad through raw evdev (stdlib only, no grab)."""
from __future__ import annotations

import errno
import fcntl
import glob
import os
import struct

EV_SYN, EV_ABS = 0x00, 0x03
SYN_REPORT, SYN_DROPPED = 0, 3
ABS_MT_SLOT, ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID = 0x2F, 0x35, 0x36, 0x39
ABS_MT_TOOL_TYPE, MT_TOOL_PALM = 0x37, 2
INPUT_PROP_POINTER, INPUT_PROP_BUTTONPAD = 0x00, 0x02
EVENT_FMT = "llHHi"
EVENT_SIZE = struct.calcsize(EVENT_FMT)


def _ioc(nr, size, type_="E", dir_=2):
    return (dir_ << 30) | (size << 16) | (ord(type_) << 8) | nr


def _bits(fd, nr, nbytes=96):
    buf = bytearray(nbytes)
    fcntl.ioctl(fd, _ioc(nr, nbytes), buf)
    return buf


def _has_bit(buf, bit):
    return bit // 8 < len(buf) and bool(buf[bit // 8] >> (bit % 8) & 1)


def _absinfo(fd, code):
    buf = bytearray(24)
    fcntl.ioctl(fd, _ioc(0x40 + code, 24), buf)
    _value, mn, mx, *_ = struct.unpack("6i", buf)
    return mn, mx


def _name(fd):
    buf = bytearray(256)
    fcntl.ioctl(fd, _ioc(0x06, 256), buf)
    return bytes(buf).split(b"\0", 1)[0].decode(errors="replace")


class NoTouchpad(RuntimeError):
    """No touchpad could be opened. `denied` is True when device nodes existed but were refused (permissions)."""

    def __init__(self, message, denied=False):
        super().__init__(message)
        self.denied = denied


def find_touchpad(path=None):
    """Return the event device path of the touchpad."""
    if path:
        return path
    denied = False
    for p in sorted(glob.glob("/dev/input/event*")):
        try:
            fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
        except OSError as e:
            denied = denied or e.errno in (errno.EACCES, errno.EPERM)
            continue
        try:
            abs_bits = _bits(fd, 0x20 + EV_ABS)
            if not (_has_bit(abs_bits, ABS_MT_POSITION_X) and _has_bit(abs_bits, ABS_MT_POSITION_Y)):
                continue
            props = _bits(fd, 0x09)
            if _name(fd).startswith("TouchPad+"):
                continue  # our own virtual device
            if _has_bit(props, INPUT_PROP_POINTER) or "touchpad" in _name(fd).lower():
                return p
        except OSError:
            pass
        finally:
            os.close(fd)
    if denied:
        raise NoTouchpad("permission denied on /dev/input/event*, so no touchpad can be read. "
                         "Run the installer again (it sets up access) or see packaging/README.md", denied=True)
    raise NoTouchpad("no multi-touch touchpad found (pass --device /dev/input/eventN if yours is unusual)")


class SlotTracker:
    """Turns raw multitouch events into frames of touch positions (pure; testable).

    The kernel drops any ABS_MT_* event whose value equals that slot's previous
    value, and does not clear a slot's coordinates when the finger lifts. So a new
    touch may arrive WITHOUT an X (or Y) event if it lands exactly where the last
    touch in that slot ended (common on the clamped pad edge). Coordinates must
    therefore persist per slot across touches instead of resetting on touch-down.
    """

    def __init__(self):
        self.slot = 0
        self.pos = {}        # slot -> [x, y] raw, retained across touches
        self.active = set()  # slots currently touching
        self.palms = set()   # slots the kernel flags as palm
        self._dropped = False

    def snapshot(self):
        """{slot: (x, y)} raw, for touches currently down (palms excluded)."""
        return {sl: tuple(self.pos[sl]) for sl in sorted(self.active) if sl not in self.palms}

    def feed(self, etype, code, value):
        """Feed one event; returns a list of raw (x, y) at SYN_REPORT, else None."""
        if etype == EV_SYN:
            if code == SYN_DROPPED:  # buffer overrun: state is untrustworthy until resync
                self._dropped = True
                self.active.clear()
                self.palms.clear()
            elif code == SYN_REPORT:
                if self._dropped:
                    self._dropped = False
                    return []
                return list(self.snapshot().values())
            return None
        if etype != EV_ABS or self._dropped:
            return None
        if code == ABS_MT_SLOT:
            self.slot = value
        elif code == ABS_MT_TRACKING_ID:
            self.palms.discard(self.slot)
            if value == -1:
                self.active.discard(self.slot)
            else:
                self.active.add(self.slot)
                self.pos.setdefault(self.slot, [0, 0])
        elif code == ABS_MT_TOOL_TYPE:
            (self.palms.add if value == MT_TOOL_PALM else self.palms.discard)(self.slot)
        elif code == ABS_MT_POSITION_X:
            self.pos.setdefault(self.slot, [0, 0])[0] = value
        elif code == ABS_MT_POSITION_Y:
            self.pos.setdefault(self.slot, [0, 0])[1] = value
        return None


class Touchpad:
    def __init__(self, path=None):
        self.path = find_touchpad(path)
        self.fd = os.open(self.path, os.O_RDONLY)
        self.name = _name(self.fd)
        self.min_x, self.max_x = _absinfo(self.fd, ABS_MT_POSITION_X)
        self.min_y, self.max_y = _absinfo(self.fd, ABS_MT_POSITION_Y)
        self.tracker = SlotTracker()
        self._buf = b""

    def close(self):
        os.close(self.fd)

    def _norm(self, x, y):
        nx = (x - self.min_x) / max(1, self.max_x - self.min_x)
        ny = (y - self.min_y) / max(1, self.max_y - self.min_y)
        return min(1.0, max(0.0, nx)), min(1.0, max(0.0, ny))

    def events(self):
        """Yield raw (type, code, value) events forever."""
        while True:
            data = os.read(self.fd, EVENT_SIZE * 64)
            if not data:
                return
            self._buf += data
            while len(self._buf) >= EVENT_SIZE:
                chunk, self._buf = self._buf[:EVENT_SIZE], self._buf[EVENT_SIZE:]
                _s, _us, etype, code, value = struct.unpack(EVENT_FMT, chunk)
                yield etype, code, value

    def frames(self):
        """Yield a list of normalized (x, y) touches after every SYN_REPORT."""
        for etype, code, value in self.events():
            frame = self.tracker.feed(etype, code, value)
            if frame is not None:
                yield [self._norm(x, y) for x, y in frame]
