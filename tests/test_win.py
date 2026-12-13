"""The Windows port's logic that does not need Windows: report decoding, what a scan causes, paths, structures."""
import ctypes
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

from touchpadplus import compat, config
from touchpadplus.gestures import EdgeGestureEngine
from touchpadplus.win import actions, autostart, background, native, ptp


class FakeReader:
    """A touchpad with 3 slots per report. A report is a dict: {"count": n, "slots": [(id, x, y, tip, confident)]}."""
    slots, x_range, y_range = 3, (0, 1000), (0, 500)

    def contact_count(self, report):
        return report["count"]

    def read_slot(self, report, i):
        return report["slots"][i]


def report(count, *slots):
    return {"count": count, "slots": list(slots)}


class Decoder(unittest.TestCase):
    def setUp(self):
        self.d = ptp.Decoder(FakeReader())

    def test_one_finger_is_normalised_to_0_1(self):
        self.assertEqual(self.d.feed(report(1, (7, 500, 250, True, True))), [(0.5, 0.5)])

    def test_two_fingers_come_out_in_contact_id_order(self):
        out = self.d.feed(report(2, (9, 100, 100, True, True), (3, 900, 400, True, True)))
        self.assertEqual(out, [(0.9, 0.8), (0.1, 0.2)])

    def test_a_lifted_finger_is_listed_once_with_the_tip_up_and_then_nothing_touches(self):
        self.assertEqual(self.d.feed(report(1, (1, 0, 0, False, True))), [])
        self.assertEqual(self.d.feed(report(0)), [])

    def test_a_palm_is_dropped(self):
        out = self.d.feed(report(2, (1, 100, 100, True, False), (2, 600, 250, True, True)))
        self.assertEqual(out, [(0.6, 0.5)])

    def test_slots_after_the_count_are_ignored(self):
        out = self.d.feed(report(1, (1, 500, 250, True, True), (0, 999, 499, True, True), (0, 1, 1, True, True)))
        self.assertEqual(out, [(0.5, 0.5)])

    def test_a_scan_split_over_two_reports_is_returned_once_complete(self):
        first = report(4, *[(i, 100 * i, 50 * i, True, True) for i in (1, 2, 3)])
        self.assertIsNone(self.d.feed(first))
        out = self.d.feed(report(0, (4, 400, 200, True, True)))
        self.assertEqual(len(out), 4)
        self.assertEqual(out[3], (0.4, 0.4))

    def test_values_outside_the_range_are_clamped(self):
        self.assertEqual(self.d.feed(report(1, (1, 5000, -20, True, True))), [(1.0, 0.0)])


class Session(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "config.toml")
        self.now = 100.0
        self.dispatch = mock.Mock()
        self.freeze = mock.Mock(held=False)
        self.engine = EdgeGestureEngine(config.load(self.path)[0])   # defaults: right edge = volume, lock on
        self.s = background.Session(self.engine, self.dispatch, self.freeze, self.path, clock=lambda: self.now,
                                    log=lambda m: None)

    def slide_up_the_right_edge(self):
        for y in (0.8, 0.78, 0.7, 0.6, 0.5):
            self.s.on_scan([(0.97, y)])

    def test_sliding_the_right_edge_changes_the_volume_and_freezes_the_pointer(self):
        self.slide_up_the_right_edge()
        self.assertTrue(self.dispatch.submit.called)
        action, units = self.dispatch.submit.call_args[0]
        self.assertEqual(action, "volume")
        self.assertGreater(units, 0)
        self.freeze.hold.assert_called()

    def test_lifting_the_finger_lets_the_pointer_go(self):
        self.slide_up_the_right_edge()
        self.s.on_scan([])
        self.freeze.release.assert_called()

    def test_touching_the_middle_of_the_pad_never_freezes_or_acts(self):
        for y in (0.5, 0.4, 0.3):
            self.s.on_scan([(0.5, y)])
        self.freeze.hold.assert_not_called()
        self.dispatch.submit.assert_not_called()

    def test_a_pinned_pointer_is_let_go_when_the_scans_stop(self):
        self.freeze.held = True
        self.now += background.IDLE_RELEASE_SECONDS + 0.1
        self.s.on_tick()
        self.freeze.release.assert_called()

    def test_changed_settings_are_picked_up_and_a_broken_file_is_ignored(self):
        with open(self.path, "w") as f:
            f.write('[right]\naction = "brightness"\nunits_per_pad = 50\n')
        os.utime(self.path, (1, 1))
        self.s.on_tick()
        self.assertEqual(self.engine.cfg.edges["right"].action, "brightness")
        with open(self.path, "w") as f:
            f.write("this is [not toml")
        os.utime(self.path, (2, 2))
        self.s.on_tick()
        self.assertEqual(self.engine.cfg.edges["right"].action, "brightness")


class Structures(unittest.TestCase):
    def test_the_hid_structures_have_the_sizes_windows_documents(self):
        for name, size in native.EXPECTED_SIZES.items():
            self.assertEqual(ctypes.sizeof(getattr(native, name)), size, name)

    def test_raw_input_header_and_device_registration_sizes_on_64_bit(self):
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            self.skipTest("64-bit only")
        self.assertEqual(ctypes.sizeof(native.RAWINPUTHEADER), 24)
        self.assertEqual(ctypes.sizeof(native.RAWINPUTDEVICE), 16)


class Paths(unittest.TestCase):
    def test_settings_live_in_appdata_on_windows(self):
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(os.environ, {"APPDATA": r"C:\U\a\Roaming"}):
            self.assertEqual(compat.config_dir(), os.path.join(r"C:\U\a\Roaming", "TouchPad+"))

    def test_settings_live_in_dot_config_elsewhere(self):
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(compat.config_dir(), os.path.expanduser("~/.config/touchpadplus"))

    def test_the_autostart_command_quotes_a_path_with_spaces(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", r"C:\Program Files\TouchPad+\TouchPad+.exe"):
            self.assertEqual(autostart._quote(autostart.background_command()),
                             r'"C:\Program Files\TouchPad+\TouchPad+.exe" --background')

    def test_from_source_the_autostart_command_runs_the_package(self):
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertEqual(autostart.background_command()[-3:], ["-m", "touchpadplus.win", "--background"])


class Actions(unittest.TestCase):
    def test_volume_presses_one_key_pair_per_two_percent(self):
        keys = []
        user32 = types.SimpleNamespace(keybd_event=lambda vk, scan, flags, extra: keys.append((vk, flags)))
        with mock.patch.object(native, "api", return_value=types.SimpleNamespace(user32=user32)):
            actions.volume(6)
            actions.volume(-2)
        up = [k for k in keys if k[0] == actions.VK_VOLUME_UP]
        down = [k for k in keys if k[0] == actions.VK_VOLUME_DOWN]
        self.assertEqual((len(up), len(down)), (6, 2))   # 3 presses of (down, up) and 1 press of (down, up)
        self.assertEqual({f for _, f in keys}, {actions.KEYEVENTF_EXTENDEDKEY,
                                                actions.KEYEVENTF_EXTENDEDKEY | actions.KEYEVENTF_KEYUP})

    def test_the_scripts_carry_the_requested_change(self):
        self.assertIn("(-7)", actions.BRIGHTNESS_PS % {"delta": -7})
        self.assertIn("(30) * 10000000", actions.SEEK_PS % {"delta": 30})

    def test_powershell_failures_are_reported_not_raised(self):
        with mock.patch.object(actions.subprocess, "run", side_effect=OSError("no powershell")):
            self.assertEqual(actions.run_powershell("x"), (False, "no powershell"))


class Entry(unittest.TestCase):
    def test_version_and_help(self):
        from touchpadplus.win import app
        for args in (["--version"], ["--help"]):
            with mock.patch("builtins.print") as p:
                self.assertEqual(app.main(args), 0)
                self.assertTrue(p.called)


if __name__ == "__main__":
    unittest.main()
