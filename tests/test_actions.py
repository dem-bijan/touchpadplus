import os
import subprocess
import tempfile
import unittest
from unittest import mock

from touchpadplus import actions

WPCTL, PACTL = "/usr/bin/wpctl", "/usr/bin/pactl"


class FakeSystem:
    """Stands in for actions._run and shutil.which: `programs` is what is installed, `replies` maps a
    command prefix to (exit code, stdout)."""

    def __init__(self, programs=(), replies=None):
        self.programs, self.replies, self.calls, self.logs = set(programs), replies or {}, [], []

    def which(self, name):
        return f"/usr/bin/{name}" if name in self.programs else None

    def run(self, *cmd, **_kw):
        self.calls.append(cmd)
        for prefix, (code, out) in self.replies.items():
            if cmd[:len(prefix)] == prefix:
                return subprocess.CompletedProcess(cmd, code, out, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def __enter__(self):
        self._patches = [mock.patch.object(actions.shutil, "which", self.which),
                         mock.patch.object(actions, "_run", self.run),
                         mock.patch.object(actions, "_log", self.logs.append)]
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self._patches:
            p.stop()


def chain(label, *backends):
    return actions._Chain(label, *backends)  # a fresh one: the real ones remember what worked


class Volume(unittest.TestCase):
    def volume(self):
        return chain("volume", actions._volume_wpctl, actions._volume_pactl)

    def test_wpctl_raise_unmutes_then_sets(self):
        with FakeSystem({"wpctl"}) as sys_:
            self.assertTrue(self.volume()(5))
        self.assertEqual(sys_.calls, [("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"),
                                      ("wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+")])

    def test_wpctl_lower_does_not_touch_mute(self):
        with FakeSystem({"wpctl"}) as sys_:
            self.assertTrue(self.volume()(-3))
        self.assertEqual(sys_.calls, [("wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "3%-")])

    def test_pactl_when_there_is_no_wpctl(self):
        replies = {("pactl", "get-sink-volume"): (0, "Volume: front-left: 42000 /  64% / -11.93 dB,   front-right: 42000 /  64%")}
        with FakeSystem({"pactl"}, replies) as sys_:
            self.assertTrue(self.volume()(5))
        self.assertIn(("pactl", "set-sink-volume", "@DEFAULT_SINK@", "69%"), sys_.calls)
        self.assertIn(("pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"), sys_.calls)

    def test_pactl_clamps_at_both_ends(self):
        for current, units, expected in ((98, 5, "100%"), (2, -5, "0%")):
            replies = {("pactl", "get-sink-volume"): (0, f"Volume: front-left: 1 / {current}% / 0 dB")}
            with FakeSystem({"pactl"}, replies) as sys_:
                self.volume()(units)
            self.assertIn(("pactl", "set-sink-volume", "@DEFAULT_SINK@", expected), sys_.calls)

    def test_falls_back_when_wpctl_cannot_reach_a_server(self):
        replies = {("wpctl",): (1, ""), ("pactl", "get-sink-volume"): (0, "Volume: 1 / 50% / 0 dB")}
        with FakeSystem({"wpctl", "pactl"}, replies) as sys_:
            self.assertTrue(self.volume()(5))
        self.assertIn(("pactl", "set-sink-volume", "@DEFAULT_SINK@", "55%"), sys_.calls)

    def test_remembers_the_backend_that_worked(self):
        replies = {("wpctl",): (1, ""), ("pactl", "get-sink-volume"): (0, "Volume: 1 / 50% / 0 dB")}
        with FakeSystem({"wpctl", "pactl"}, replies) as sys_:
            vol = self.volume()
            vol(5)
            sys_.calls.clear()
            vol(5)
        self.assertFalse(any(c[0] == "wpctl" for c in sys_.calls), sys_.calls)

    def test_nothing_installed_warns_once(self):
        with FakeSystem() as sys_:
            vol = self.volume()
            self.assertFalse(vol(5))
            self.assertFalse(vol(5))
        self.assertEqual(len(sys_.logs), 1)
        self.assertIn("no working volume backend", sys_.logs[0])


class Brightness(unittest.TestCase):
    GNOME_GET = ("gdbus", "call", "--session", "--dest", "org.gnome.SettingsDaemon.Power")

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        patcher = mock.patch.object(actions, "BACKLIGHT_DIR", self.dir.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def add_backlight(self, name, kind, cur, top):
        base = os.path.join(self.dir.name, name)
        os.makedirs(base)
        for file, value in (("type", kind), ("brightness", cur), ("max_brightness", top)):
            with open(os.path.join(base, file), "w") as f:
                f.write(f"{value}\n")

    def brightness(self):
        return chain("brightness", actions._brightness_gnome, actions._brightness_logind,
                     actions._brightness_brightnessctl)

    def test_gnome_reads_then_writes_the_percentage(self):
        replies = {self.GNOME_GET + ("--object-path", "/org/gnome/SettingsDaemon/Power", "--method",
                                     "org.freedesktop.DBus.Properties.Get"): (0, "(<79>,)")}
        with FakeSystem({"gdbus"}, replies) as sys_:
            self.assertTrue(self.brightness()(5))
        self.assertIn("<int32 84>", sys_.calls[-1])

    def test_gnome_never_goes_fully_dark_or_past_full(self):
        for current, units, expected in ((3, -5, "<int32 1>"), (98, 5, "<int32 100>")):
            replies = {self.GNOME_GET: (0, f"(<{current}>,)")}
            with FakeSystem({"gdbus"}, replies) as sys_:
                self.brightness()(units)
            self.assertIn(expected, sys_.calls[-1])

    def test_a_pc_without_a_backlight_is_not_a_gnome_success(self):
        replies = {self.GNOME_GET: (0, "(<-1>,)")}
        with FakeSystem({"gdbus"}, replies) as sys_:
            self.assertFalse(self.brightness()(5))
        self.assertFalse(any("org.freedesktop.DBus.Properties.Set" in c for c in sys_.calls))

    def test_logind_is_used_when_gnome_is_not_there(self):
        self.add_backlight("intel_backlight", "raw", 36840, 120000)
        replies = {self.GNOME_GET: (1, "")}
        with FakeSystem({"gdbus"}, replies) as sys_:
            self.assertTrue(self.brightness()(5))
        set_call = sys_.calls[-1]
        self.assertEqual(set_call[-3:], ("backlight", "intel_backlight", "42840"))
        self.assertIn("org.freedesktop.login1.Session.SetBrightness", set_call)

    def test_logind_never_goes_fully_dark(self):
        self.add_backlight("intel_backlight", "raw", 1300, 120000)
        with FakeSystem({"gdbus"}, {self.GNOME_GET: (1, "")}) as sys_:
            self.brightness()(-5)
        self.assertEqual(sys_.calls[-1][-1], "1200")  # 1% of the range

    def test_logind_stops_at_full(self):
        self.add_backlight("intel_backlight", "raw", 119000, 120000)
        with FakeSystem({"gdbus"}, {self.GNOME_GET: (1, "")}) as sys_:
            self.brightness()(5)
        self.assertEqual(sys_.calls[-1][-1], "120000")

    def test_already_at_the_limit_is_not_an_error(self):
        self.add_backlight("intel_backlight", "raw", 120000, 120000)
        with FakeSystem({"gdbus"}, {self.GNOME_GET: (1, "")}) as sys_:
            self.assertTrue(self.brightness()(5))
        self.assertFalse(any("SetBrightness" in " ".join(c) for c in sys_.calls))

    def test_prefers_firmware_over_platform_over_raw(self):
        self.add_backlight("a_raw", "raw", 10, 100)
        self.add_backlight("b_platform", "platform", 20, 100)
        self.add_backlight("c_firmware", "firmware", 30, 100)
        self.assertEqual(actions.backlight(), ("c_firmware", 30, 100))

    def test_ignores_broken_backlight_entries(self):
        self.add_backlight("good", "raw", 5, 10)
        os.makedirs(os.path.join(self.dir.name, "broken"))
        self.assertEqual(actions.backlight(), ("good", 5, 10))

    def test_no_backlight_directory_at_all(self):
        with mock.patch.object(actions, "BACKLIGHT_DIR", "/nonexistent/backlight"):
            self.assertIsNone(actions.backlight())

    def test_brightnessctl_is_the_last_resort(self):
        replies = {self.GNOME_GET: (1, "")}
        with FakeSystem({"gdbus", "brightnessctl"}, replies) as sys_:
            self.assertTrue(self.brightness()(-5))
        self.assertEqual(sys_.calls[-1], ("brightnessctl", "-q", "set", "5%-"))


if __name__ == "__main__":
    unittest.main()
