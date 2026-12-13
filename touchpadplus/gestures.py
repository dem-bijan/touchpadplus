"""Pure edge-slide gesture state machine (no I/O, unit-testable).

Feed it frames: lists of (x, y) touch points normalized to 0..1 with the
origin at the top-left.  It returns Gesture(action, units) events.

A touch that lands inside an edge zone becomes a *candidate* for every zone it
touches (a bottom-right corner is both "right" and "bottom").  The edge is
chosen only once the finger has moved: sliding vertically picks a side edge,
sliding horizontally picks the bottom edge.  The travel used to decide is not
counted toward the slide, so a finger settling on the pad can't add drift.
"""
from __future__ import annotations

from dataclasses import dataclass, field

RIGHT, LEFT, BOTTOM = "right", "left", "bottom"
ACTIONS = ("none", "volume", "brightness", "seek")


@dataclass
class EdgeConfig:
    action: str                 # "none" | "volume" | "brightness" | "seek"
    units_per_pad: float        # action units for one full slide along the edge
    margin: float = 0.06        # this edge's zone depth (fraction of pad)
    lock: bool = True           # freeze the pointer while sliding on this edge


@dataclass
class GestureConfig:
    engage: float = 0.015       # travel needed before a slide locks to an edge
    leave_extra: float = 0.08   # drifting this far past an edge's margin cancels the slide
    ignore_top: float = 0.0     # optional: ignore touches in this top band (palm/ghost filter)
    edges: dict = field(default_factory=lambda: {
        RIGHT: EdgeConfig("volume", 100.0),
        LEFT: EdgeConfig("brightness", 100.0),
        BOTTOM: EdgeConfig("seek", 120.0),
    })


@dataclass
class Gesture:
    action: str
    units: int  # signed, whole units


class EdgeGestureEngine:
    def __init__(self, cfg: GestureConfig | None = None, trace=None):
        self.cfg = cfg or GestureConfig()
        self.trace = trace  # optional callable(str) for debugging
        self._blocked = False  # True until all fingers lift after a cancel
        self._reset()

    # -- helpers -----------------------------------------------------------
    def _log(self, msg):
        if self.trace:
            self.trace(msg)

    def _reset(self):
        self.cands = []    # candidate edges while undecided
        self.edge = None   # locked edge
        self.start = None  # touch-down position
        self.last = None
        self.acc = 0.0     # fractional units carried between frames

    def _cancel(self, why):
        self._log(f"cancel: {why}")
        self._reset()
        self._blocked = True

    @staticmethod
    def _depth(edge, x, y):
        return {RIGHT: 1 - x, LEFT: x, BOTTOM: 1 - y}[edge]

    def _candidates(self, x, y):
        found = []
        for edge in (RIGHT, LEFT, BOTTOM):
            ec = self.cfg.edges.get(edge)
            if ec is None or ec.action == "none":
                continue
            d = self._depth(edge, x, y)
            if d <= ec.margin:
                found.append((d, edge))
        return [e for _d, e in sorted(found)]

    @property
    def holding(self):
        """True while the current touch belongs to an edge gesture and must not reach the pointer."""
        if self.start is None or self._blocked:
            return False
        if self.edge is not None:
            return self.cfg.edges[self.edge].lock
        return any(self.cfg.edges[e].lock for e in self.cands)

    def release(self, reason):
        """Give the current touch back to the pointer (e.g. a physical click happened)."""
        if self.start is not None:
            self._cancel(reason)

    # -- main --------------------------------------------------------------
    def update(self, touches):
        if self.cfg.ignore_top:
            touches = [t for t in touches if t[1] >= self.cfg.ignore_top]
        if not touches:
            self._reset()
            self._blocked = False
            return []
        if len(touches) > 1:
            if not self._blocked and self.start is not None:
                self._log("cancel: second finger")
            self._reset()
            self._blocked = True
            return []
        if self._blocked:
            return []

        x, y = touches[0][0], touches[0][1]

        if self.start is None:  # touch-down
            cands = self._candidates(x, y)
            if not cands:
                self._blocked = True  # started mid-pad: normal pointer use
                return []
            self.cands, self.start, self.last = cands, (x, y), (x, y)
            self._log(f"touch ({x:.2f},{y:.2f}) candidates={cands}")
            return []

        if self.edge is None:  # decide the edge from the direction of travel
            self.cands = [e for e in self.cands
                          if self._depth(e, x, y) <= self.cfg.edges[e].margin + self.cfg.leave_extra]
            if not self.cands:
                self._cancel("left the edge zone before locking")
                return []
            dx, dy = x - self.start[0], y - self.start[1]
            if max(abs(dx), abs(dy)) < self.cfg.engage:
                return []
            for e in self.cands:
                along, across = (abs(dy), abs(dx)) if e in (RIGHT, LEFT) else (abs(dx), abs(dy))
                if along >= self.cfg.engage and along > across:
                    self.edge, self.last, self.acc = e, (x, y), 0.0
                    self._log(f"lock {e} ({self.cfg.edges[e].action})")
                    return []
            self._cancel(f"diagonal/inward move dx={dx:+.2f} dy={dy:+.2f} candidates={self.cands}")
            return []

        ec = self.cfg.edges[self.edge]
        if self._depth(self.edge, x, y) > ec.margin + self.cfg.leave_extra:
            self._cancel(f"drifted off the {self.edge} edge")
            return []

        # Slide up / right = positive.
        vertical = self.edge in (RIGHT, LEFT)
        delta = (self.last[1] - y) if vertical else (x - self.last[0])
        self.last = (x, y)
        self.acc += delta * ec.units_per_pad
        whole = int(self.acc)  # truncates toward zero
        if whole == 0:
            return []
        self.acc -= whole
        return [Gesture(ec.action, whole)]
