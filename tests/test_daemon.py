import unittest

from touchpadplus.daemon import Daemon
from touchpadplus.gestures import EdgeGestureEngine, GestureConfig
from touchpadplus.passthrough import (BTN_TOUCH, BTN_TOOL_DOUBLETAP, BTN_TOOL_FINGER, EV_ABS, EV_KEY, EV_SYN,
                                      Forwarder)

W, H = 1343, 767
SLOT, TRK, X, Y = 0x2F, 0x39, 0x35, 0x36
BTN_LEFT = 0x110


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


class Rig:
    """A Daemon with a fake virtual pad; records what would reach the compositor."""

    def __init__(self, cfg=None):
        self.out, self.gestures, self.clock, self.tid = [], [], Clock(), 100
        self.dispatch = type("D", (), {"submit": lambda s, a, u: self.gestures.append((a, u))})()
        self.sink = type("S", (), {"close": lambda s: None})()
        self.d = Daemon(EdgeGestureEngine(cfg or GestureConfig()), (0, W, 0, H), dispatch=self.dispatch,
                        lock_factory=lambda: (self.sink, Forwarder(self.out.extend)), clock=self.clock, log=lambda m: None)

    def ev(self, t, c, v):
        self.d.handle(t, c, v)

    def frame(self, touches):
        """touches: {slot: (nx, ny) or None for lift}. Positions are 0..1 fractions."""
        for slot, p in touches.items():
            self.ev(EV_ABS, SLOT, slot)
            if p is None:
                self.ev(EV_ABS, TRK, -1)
            else:
                if slot not in self.d.tracker.active:
                    self.tid += 1
                    self.ev(EV_ABS, TRK, self.tid)
                self.ev(EV_ABS, X, round(p[0] * W))
                self.ev(EV_ABS, Y, round(p[1] * H))
        self.ev(EV_SYN, 0, 0)
        self.clock.t += 0.01

    def codes(self):
        return [(t, c, v) for t, c, v in self.out if t != EV_SYN]


class PointerLockTests(unittest.TestCase):
    def test_midpad_movement_is_forwarded(self):
        r = Rig()
        for i in range(10):
            r.frame({0: (0.4 + i * 0.01, 0.5)})
        r.frame({0: None})
        self.assertTrue(any(c == X for _t, c, _v in r.out if _t == EV_ABS))
        self.assertIn((EV_KEY, BTN_TOUCH, 1), r.codes())
        self.assertIn((EV_KEY, BTN_TOUCH, 0), r.codes())
        self.assertEqual(r.gestures, [])

    def test_edge_slide_never_reaches_the_pointer(self):
        r = Rig()
        for i in range(30):
            r.frame({0: (0.99, 0.9 - i * 0.02)})
        r.frame({0: None})
        self.assertEqual(r.out, [])  # nothing forwarded at all: cursor frozen
        self.assertGreater(sum(u for a, u in r.gestures if a == "volume"), 0)

    def test_corner_slide_up_and_bottom_slide_are_locked_too(self):
        r = Rig()
        for i in range(30):
            r.frame({0: (0.97, 0.98 - i * 0.015)})
        r.frame({0: None})
        for i in range(30):
            r.frame({0: (0.3 + i * 0.01, 0.99)})
        r.frame({0: None})
        self.assertEqual(r.out, [])
        self.assertTrue({a for a, _u in r.gestures} >= {"volume", "seek"})

    def test_cancelled_gesture_hands_touch_back(self):
        r = Rig()
        r.frame({0: (0.99, 0.5)})
        self.assertEqual(r.out, [])  # held on touch-down
        for i in range(1, 12):  # then it drifts into the pad: not an edge slide any more
            r.frame({0: (0.99 - i * 0.03, 0.5)})
        self.assertIn((EV_KEY, BTN_TOUCH, 1), r.codes())  # forwarded from here on
        self.assertEqual(r.gestures, [])

    def test_quick_tap_in_edge_zone_still_clicks(self):
        r = Rig()
        r.frame({0: (0.99, 0.5)})
        r.clock.t += 0.05
        r.frame({0: None})
        codes = r.codes()
        self.assertIn((EV_KEY, BTN_TOUCH, 1), codes)
        self.assertIn((EV_KEY, BTN_TOUCH, 0), codes)
        self.assertLess(codes.index((EV_KEY, BTN_TOUCH, 1)), codes.index((EV_KEY, BTN_TOUCH, 0)))

    def test_long_rest_in_edge_zone_is_not_a_tap(self):
        r = Rig()
        r.frame({0: (0.99, 0.5)})
        r.clock.t += 1.0
        r.frame({0: None})
        self.assertEqual(r.out, [])

    def test_click_while_held_forwards_touch_then_button(self):
        r = Rig()
        r.frame({0: (0.5, 0.99)})  # resting in the bottom zone
        r.ev(EV_KEY, BTN_LEFT, 1)
        r.ev(EV_SYN, 0, 0)
        codes = r.codes()
        self.assertLess(codes.index((EV_KEY, BTN_TOUCH, 1)), codes.index((EV_KEY, BTN_LEFT, 1)))

    def test_second_finger_hands_both_touches_back(self):
        r = Rig()
        r.frame({0: (0.99, 0.6)})
        r.frame({0: (0.99, 0.55), 1: (0.5, 0.5)})
        self.assertIn((EV_KEY, BTN_TOOL_DOUBLETAP, 1), r.codes())

    def test_per_edge_lock_off_forwards_that_edge(self):
        cfg = GestureConfig()
        cfg.edges["right"].lock = False
        r = Rig(cfg)
        for i in range(30):
            r.frame({0: (0.99, 0.9 - i * 0.02)})
        self.assertTrue(r.out)  # pointer moves as before
        self.assertGreater(sum(u for a, u in r.gestures if a == "volume"), 0)

    def test_no_sink_when_every_lock_is_off(self):
        cfg = GestureConfig()
        for e in cfg.edges.values():
            e.lock = False
        r = Rig(cfg)
        self.assertIsNone(r.d.sink)

    def test_lock_factory_failure_degrades_gracefully(self):
        def boom():
            raise PermissionError("/dev/uinput")
        logs = []
        d = Daemon(EdgeGestureEngine(), (0, W, 0, H), lock_factory=boom, log=logs.append)
        self.assertIsNone(d.sink)
        self.assertTrue(any("unavailable" in m for m in logs))


class ForwarderTests(unittest.TestCase):
    def test_new_touch_ids_tools_and_lift(self):
        out = []
        f = Forwarder(out.extend)
        f.apply({0: (10, 20)})
        self.assertIn((EV_ABS, 0x39, 1), out)
        self.assertIn((EV_KEY, BTN_TOOL_FINGER, 1), out)
        out.clear()
        f.apply({0: (10, 20)})  # no change -> nothing emitted
        self.assertEqual(out, [])
        f.apply({0: (11, 20), 1: (50, 60)})
        self.assertIn((EV_KEY, BTN_TOOL_FINGER, 0), out)
        self.assertIn((EV_KEY, BTN_TOOL_DOUBLETAP, 1), out)
        out.clear()
        f.apply({})
        self.assertEqual([e for e in out if e[1] == 0x39], [(EV_ABS, 0x39, -1), (EV_ABS, 0x39, -1)])
        self.assertIn((EV_KEY, BTN_TOUCH, 0), out)


if __name__ == "__main__":
    unittest.main()
