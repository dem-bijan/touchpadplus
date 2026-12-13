"""The event loop: touches -> gestures -> actions, with optional pointer lock."""
from __future__ import annotations

import sys
import time

from . import config
from .device import SlotTracker
from .passthrough import SYNTHESIZED_KEYS

EV_KEY = 0x01
TAP_MAX_SECONDS = 0.25  # a held edge touch shorter than this is replayed as a normal tap


def _log(msg):
    print(f"touchpadplus: {msg}", file=sys.stderr, flush=True)


class Daemon:
    def __init__(self, engine, bounds, dispatch=None, lock_factory=None, cfg_path=None,
                 clock=time.monotonic, log=_log):
        """bounds=(min_x, max_x, min_y, max_y); lock_factory() -> (sink, forwarder) or raises."""
        self.engine, self.dispatch, self.lock_factory = engine, dispatch, lock_factory
        self.min_x, self.max_x, self.min_y, self.max_y = bounds
        self.clock, self.log = clock, log
        self.tracker = SlotTracker()
        self.sink = self.fwd = None
        self.cfg_path = cfg_path
        self._cfg_seen, self._cfg_checked = self._mtime(), clock()
        self._lock_failed = False
        self._reset_hold()
        self.sync_lock()

    # -- pointer-lock plumbing ----------------------------------------------
    def _reset_hold(self):
        self._prev_hold, self._hold_since, self._was_locked, self._held = False, None, False, {}

    def wants_lock(self):
        return self.lock_factory is not None and any(e.lock and e.action != "none"
                                                     for e in self.engine.cfg.edges.values())

    def sync_lock(self):
        """Open or close the grab to match the config. Only called when no finger is down."""
        if self.wants_lock() and self.sink is None and not self._lock_failed:
            try:
                self.sink, self.fwd = self.lock_factory()
                self.log("pointer lock on")
            except Exception as e:  # no /dev/uinput access, etc.: carry on without the lock
                self._lock_failed = True
                self.log(f"pointer lock unavailable ({e}); gestures work, the cursor will still move")
        elif not self.wants_lock() and self.sink is not None:
            self.close()
            self.log("pointer lock off")

    def close(self):
        if self.sink is not None:
            try:
                self.sink.close()
            finally:
                self.sink = self.fwd = None
                self._reset_hold()

    # -- config reload -------------------------------------------------------
    def _mtime(self):
        import os
        try:
            return os.stat(self.cfg_path).st_mtime if self.cfg_path else 0
        except OSError:
            return 0

    def _maybe_reload(self):
        now = self.clock()
        if self.cfg_path and now - self._cfg_checked > 1:
            self._cfg_checked = now
            m = self._mtime()
            if m != self._cfg_seen:
                self._cfg_seen = m
                try:
                    self.engine.cfg = config.load(self.cfg_path)[0]
                    self.log("config reloaded")
                except Exception as e:  # keep the old config on a bad file
                    self.log(f"bad config ignored: {e}")
                self.sync_lock()

    # -- events ----------------------------------------------------------------
    def norm(self, x, y):
        nx = (x - self.min_x) / max(1, self.max_x - self.min_x)
        ny = (y - self.min_y) / max(1, self.max_y - self.min_y)
        return min(1.0, max(0.0, nx)), min(1.0, max(0.0, ny))

    def handle(self, etype, code, value):
        if etype == EV_KEY:
            self._on_key(code, value)
            return
        frame = self.tracker.feed(etype, code, value)
        if frame is not None:
            self._on_frame(frame)

    def _on_key(self, code, value):
        if self.sink is None or code in SYNTHESIZED_KEYS:
            return
        if value == 1 and self.engine.holding:
            # A physical click while a touch is held: hand the touch back first so the click lands where it should.
            self.engine.release("click")
            self._leave_hold(flush=True)
        self.fwd.key(code, value)

    def _leave_hold(self, flush):
        if flush:
            self.fwd.apply(self.tracker.snapshot())
        self._prev_hold = False
        self._hold_since, self._was_locked, self._held = None, False, {}

    def _on_frame(self, raw):
        touches = [self.norm(x, y) for x, y in raw]
        for g in self.engine.update(touches):
            if self.dispatch:
                self.dispatch.submit(g.action, g.units)
            else:
                print(f"{g.action}: {g.units:+d}", flush=True)
        if not touches:
            self._maybe_reload()
            if self.sink is None and self.wants_lock() and not self._lock_failed:
                self.sync_lock()
        if self.sink is None:
            return

        snap = self.tracker.snapshot()
        hold = self.engine.holding
        if hold:
            if self._hold_since is None:
                self._hold_since = self.clock()
            self._was_locked = self._was_locked or self.engine.edge is not None
            self._held = snap
            self.fwd.apply({})  # held touches never reach the pointer
        else:
            if self._prev_hold and not snap and not self._was_locked \
                    and self.clock() - self._hold_since < TAP_MAX_SECONDS:
                # Touched an edge zone briefly without sliding: replay it so taps still click.
                self.fwd.apply(self._held)
                self.fwd.apply({})
            if self._prev_hold:
                self._hold_since, self._was_locked, self._held = None, False, {}
            self.fwd.apply(snap)
        self._prev_hold = hold
