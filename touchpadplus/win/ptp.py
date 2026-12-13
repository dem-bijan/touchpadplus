"""Windows Precision Touchpad reports to touch frames.

Pure logic with no Windows calls, so it is tested on any system. `native.PtpReader` supplies the real device layout
and field values; the tests supply a fake one.

A Precision Touchpad sends one input report per scan with a slot for every finger it can track. The first report of a
scan says how many contacts the scan holds; a touchpad that cannot fit them all in one report sends the rest in
following reports whose count is 0 (the "hybrid" mode of Microsoft's specification). A contact that has just lifted
is listed once with its tip switch off, and a contact the touchpad takes for a palm has its confidence bit off.
"""
from __future__ import annotations


class Decoder:
    """feed(report) returns the finished scan as a list of (x, y) in 0..1, or None while a scan is still arriving.

    `reader` must provide: slots (contact slots per report), x_range and y_range ((min, max) of the device's
    coordinates), contact_count(report) and read_slot(report, i) -> (contact_id, x, y, tip_down, confident).
    """

    def __init__(self, reader):
        self.reader = reader
        self.expected = self.got = 0
        self.frame = {}

    def _norm(self, value, rng):
        lo, hi = rng
        return min(1.0, max(0.0, (value - lo) / max(1, hi - lo)))

    def feed(self, report):
        r = self.reader
        count = r.contact_count(report)
        if count > 0:
            self.expected, self.got, self.frame = count, 0, {}
        elif self.expected <= self.got:
            self.expected = self.got = 0   # nothing pending and nothing touching: every finger is up
            self.frame = {}
            return []
        valid = min(self.expected - self.got, r.slots)
        for i in range(valid):
            cid, x, y, tip, confident = r.read_slot(report, i)
            if tip and confident:
                self.frame[cid] = (self._norm(x, r.x_range), self._norm(y, r.y_range))
        self.got += valid
        if self.got < self.expected:
            return None
        touches = [self.frame[c] for c in sorted(self.frame)]
        self.expected = self.got = 0
        self.frame = {}
        return touches
