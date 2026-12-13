"""The background copy of TouchPad+ on Windows: touchpad scans in, volume, brightness and seek out."""
from __future__ import annotations

import os
import sys
import time

from .. import config
from ..actions import Dispatcher
from ..gestures import EdgeGestureEngine
from . import actions, instance
from .pointer import PointerFreeze
from .touchpad import RawTouchpad

LOG_LIMIT = 256 * 1024
IDLE_RELEASE_SECONDS = 1.0   # no scan for this long while the pointer is pinned: let it go


def log_path():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "TouchPad+", "touchpadplus.log")


def make_logger():
    path = log_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        if os.path.getsize(path) > LOG_LIMIT:
            os.replace(path, path + ".old")
    except OSError:
        pass
    out = open(path, "a", encoding="utf-8", buffering=1)

    def log(message):
        out.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    return log


class Session:
    """Everything one touchpad scan can cause, apart from Windows itself, so it can be tested without Windows."""

    def __init__(self, engine, dispatch, freeze, config_path, clock=time.monotonic, log=print):
        self.engine, self.dispatch, self.freeze, self.path = engine, dispatch, freeze, config_path
        self.clock, self.log = clock, log
        self.last_scan = clock()
        self._seen = self._mtime()

    def _mtime(self):
        try:
            return os.stat(self.path).st_mtime
        except OSError:
            return 0

    def on_scan(self, touches):
        self.last_scan = self.clock()
        for g in self.engine.update(touches):
            self.dispatch.submit(g.action, g.units)
        if touches and self.engine.holding:
            self.freeze.hold()
        else:
            self.freeze.release()

    def on_tick(self):
        if self.freeze.held and self.clock() - self.last_scan > IDLE_RELEASE_SECONDS:
            self.freeze.release()
        mtime = self._mtime()
        if mtime != self._seen and not self.freeze.held:
            self._seen = mtime
            try:
                self.engine.cfg = config.load(self.path)[0]
                self.log("settings reloaded")
            except Exception as e:  # keep the old settings when the file is broken
                self.log(f"settings file ignored: {e}")


def run(config_path=None):
    claimed = instance.claim()
    if claimed is None:
        return 0   # already running
    _mutex, quit_event = claimed
    log = make_logger()
    path = config_path or config.DEFAULT_PATH
    freeze = PointerFreeze()
    freeze.clear()
    try:
        cfg, _device = config.load(path)
        session = Session(EdgeGestureEngine(cfg), Dispatcher(actions.ACTIONS), freeze, path, log=log)
        log("started")
        RawTouchpad(session.on_scan, session.on_tick, quit_handle=quit_event, log=log).run()
    except Exception as e:
        log(f"stopped by an error: {e!r}")
        return 1
    finally:
        freeze.release()
        log("stopped")
    return 0
