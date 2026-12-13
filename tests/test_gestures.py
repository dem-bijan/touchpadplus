import importlib.util
import unittest

from touchpadplus.gestures import EdgeGestureEngine, GestureConfig


def run(engine, frames):
    out = []
    for f in frames:
        out += engine.update(f)
    return out


def total(gs, action):
    return sum(g.units for g in gs if g.action == action)


class EdgeTests(unittest.TestCase):
    def test_right_edge_up_is_positive_volume(self):
        e = EdgeGestureEngine()
        frames = [[(0.97, 0.9 - i * 0.02)] for i in range(30)] + [[]]
        gs = run(e, frames)
        self.assertGreater(total(gs, "volume"), 0)

    def test_right_edge_down_is_negative(self):
        e = EdgeGestureEngine()
        gs = run(e, [[(0.97, 0.1 + i * 0.02)] for i in range(30)])
        self.assertLess(total(gs, "volume"), 0)

    def test_left_edge_brightness(self):
        e = EdgeGestureEngine()
        gs = run(e, [[(0.02, 0.9 - i * 0.02)] for i in range(30)])
        self.assertGreater(total(gs, "brightness"), 0)

    def test_bottom_edge_right_is_forward_seek(self):
        e = EdgeGestureEngine()
        gs = run(e, [[(0.2 + i * 0.02, 0.98)] for i in range(30)])
        self.assertGreater(total(gs, "seek"), 0)
        gs = run(EdgeGestureEngine(), [[(0.8 - i * 0.02, 0.98)] for i in range(30)])
        self.assertLess(total(gs, "seek"), 0)

    def test_travel_scales_units(self):
        e = EdgeGestureEngine()
        gs = run(e, [[(0.97, 0.9 - i * 0.01)] for i in range(51)])
        self.assertAlmostEqual(total(gs, "volume"), 50, delta=3)  # half the pad ~ 50%

    def test_mid_pad_touch_ignored(self):
        e = EdgeGestureEngine()
        self.assertEqual(run(e, [[(0.5, 0.9 - i * 0.02)] for i in range(30)]), [])

    def test_sliding_into_edge_from_mid_pad_ignored(self):
        e = EdgeGestureEngine()
        gs = run(e, [[(0.5 + i * 0.02, 0.5)] for i in range(26)])
        self.assertEqual(gs, [])

    def test_two_fingers_cancel_until_lift(self):
        e = EdgeGestureEngine()
        run(e, [[(0.97, 0.9)], [(0.97, 0.85)]])
        self.assertEqual(e.update([(0.97, 0.8), (0.5, 0.5)]), [])
        self.assertEqual(run(e, [[(0.97, 0.8 - i * 0.02)] for i in range(10)]), [])  # still blocked
        run(e, [[]])
        gs = run(e, [[(0.97, 0.9 - i * 0.02)] for i in range(30)])
        self.assertGreater(total(gs, "volume"), 0)

    def test_perpendicular_start_not_an_edge_slide(self):
        e = EdgeGestureEngine()
        gs = run(e, [[(0.97 - i * 0.004, 0.9 - i * 0.002)] for i in range(40)])
        self.assertEqual(gs, [])

    def test_drift_out_of_zone_cancels(self):
        e = EdgeGestureEngine()
        frames = [[(0.97, 0.9 - i * 0.02)] for i in range(10)]
        frames += [[(0.7, 0.7 - i * 0.02)] for i in range(10)]
        gs = run(e, frames)
        self.assertEqual(total(gs, "volume") > 0, True)
        self.assertEqual(run(e, [[(0.97, 0.3 - i * 0.01)] for i in range(10)]), [])  # blocked

    def test_top_band_palm_does_not_cancel_slide(self):
        cfg = GestureConfig(ignore_top=0.08)
        e = EdgeGestureEngine(cfg)
        frames = [[(0.97, 0.9 - i * 0.02), (0.0, 0.0)] for i in range(30)]
        self.assertGreater(total(run(e, frames), "volume"), 0)

    def test_disabled_edge_ignored(self):
        cfg = GestureConfig()
        cfg.edges["right"].action = "none"
        gs = run(EdgeGestureEngine(cfg), [[(0.97, 0.9 - i * 0.02)] for i in range(30)])
        self.assertEqual(gs, [])

    # --- regressions: upward slides starting in a corner used to lock onto "bottom" and die ---
    def test_upward_slide_from_bottom_right_corner_is_volume_up(self):
        for x in (0.99, 0.96, 0.945):  # all inside both the right and bottom zones
            e = EdgeGestureEngine()
            frames = [[(x, 0.97 - i * 0.015)] for i in range(40)]
            self.assertGreater(total(run(e, frames), "volume"), 20, f"x={x}")

    def test_upward_slide_from_bottom_left_corner_is_brightness_up(self):
        e = EdgeGestureEngine()
        frames = [[(0.04, 0.97 - i * 0.015)] for i in range(40)]
        self.assertGreater(total(run(e, frames), "brightness"), 20)

    def test_horizontal_slide_in_corner_is_still_seek(self):
        e = EdgeGestureEngine()
        frames = [[(0.9 + i * 0.002, 0.97)] for i in range(40)]
        gs = run(e, frames)
        self.assertGreater(total(gs, "seek"), 0)
        self.assertEqual(total(gs, "volume"), 0)

    def test_up_and_down_are_symmetric(self):
        up = total(run(EdgeGestureEngine(), [[(0.99, 0.9 - i * 0.01)] for i in range(60)]), "volume")
        down = total(run(EdgeGestureEngine(), [[(0.99, 0.3 + i * 0.01)] for i in range(60)]), "volume")
        self.assertGreater(up, 0)
        self.assertLess(down, 0)
        self.assertAlmostEqual(up, -down, delta=3)

    def test_landing_drift_not_counted(self):
        e = EdgeGestureEngine()
        # finger lands, settles 0.02 downward, then slides up 0.2
        frames = [[(0.99, 0.60)], [(0.99, 0.615)], [(0.99, 0.62)]] + [[(0.99, 0.62 - i * 0.01)] for i in range(1, 21)]
        gs = run(e, frames)
        self.assertGreater(total(gs, "volume"), 0)
        self.assertTrue(all(g.units > 0 for g in gs))

    def test_diagonal_move_cancels(self):
        e = EdgeGestureEngine()
        self.assertEqual(run(e, [[(0.97 - i * 0.01, 0.9 - i * 0.01)] for i in range(10)]), [])


@unittest.skipUnless(importlib.util.find_spec("fcntl"), "the evdev slot tracker is Linux only")
class SlotTrackerTests(unittest.TestCase):
    """Kernel drops ABS_MT events equal to the slot's previous value; coordinates must persist."""

    X, Y, TRK, SLOT, SYN = (3, 0x35), (3, 0x36), (3, 0x39), (3, 0x2F), (0, 0)

    def feed(self, tr, events):
        out = []
        for (t, c), v in events:
            f = tr.feed(t, c, v)
            if f is not None:
                out.append(f)
        return out

    def test_suppressed_x_on_new_touch_keeps_previous_x(self):
        from touchpadplus.device import SlotTracker
        tr = SlotTracker()
        first = self.feed(tr, [(self.SLOT, 0), (self.TRK, 5), (self.X, 1343), (self.Y, 500), (self.SYN, 0),
                               (self.TRK, -1), (self.SYN, 0)])
        self.assertEqual(first[0], [(1343, 500)])
        self.assertEqual(first[1], [])
        # second touch lands at the SAME x: the kernel sends no X event
        second = self.feed(tr, [(self.TRK, 6), (self.Y, 400), (self.SYN, 0)])
        self.assertEqual(second[0], [(1343, 400)])  # used to come out as x=0 -> "left edge"

    def test_two_slots_and_palm(self):
        from touchpadplus.device import SlotTracker
        tr = SlotTracker()
        fr = self.feed(tr, [(self.SLOT, 0), (self.TRK, 1), (self.X, 10), (self.Y, 20),
                            (self.SLOT, 1), (self.TRK, 2), (self.X, 30), (self.Y, 40), ((3, 0x37), 2), (self.SYN, 0)])
        self.assertEqual(fr[0], [(10, 20)])  # slot 1 is a palm

    def test_syn_dropped_resets(self):
        from touchpadplus.device import SlotTracker
        tr = SlotTracker()
        self.feed(tr, [(self.TRK, 1), (self.X, 1), (self.Y, 2), (self.SYN, 0)])
        fr = self.feed(tr, [((0, 3), 0), (self.X, 9), (self.SYN, 0), (self.SYN, 0)])
        self.assertEqual(fr, [[], []])


class DispatcherTests(unittest.TestCase):
    def test_worker_survives_a_crashing_action_and_coalesces(self):
        import threading
        from touchpadplus.actions import Dispatcher
        done, seen = threading.Event(), []

        def boom(units):
            raise RuntimeError("boom")

        def ok(units):
            seen.append(units)
            done.set()

        d = Dispatcher({"a": boom, "b": ok})
        d.submit("a", 3)
        d.submit("b", 2)
        d.submit("b", 5)
        self.assertTrue(done.wait(2))
        d.submit("b", 1)
        for _ in range(100):
            if sum(seen) >= 8:
                break
            threading.Event().wait(0.02)
        self.assertEqual(sum(seen), 8)  # worker still alive after the crash


if __name__ == "__main__":
    unittest.main()
