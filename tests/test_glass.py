import os
import re
import subprocess
import tempfile
import unittest
from unittest import mock

from touchpadplus import glass


class Settings(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "sub", "gui.toml")
        self.addCleanup(self.dir.cleanup)

    def test_missing_file_means_defaults(self):
        self.assertEqual(glass.load_settings(self.path), {"transparency": None, "blur": None})

    def test_round_trip(self):
        glass.save_settings({"transparency": 70, "blur": 33}, self.path)
        self.assertEqual(glass.load_settings(self.path), {"transparency": 70, "blur": 33})

    def test_unset_values_stay_unset(self):
        glass.save_settings({"transparency": 40, "blur": None}, self.path)
        self.assertEqual(glass.load_settings(self.path), {"transparency": 40, "blur": None})

    def test_out_of_range_values_are_clamped(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("transparency = 250\nblur = 999\n")
        self.assertEqual(glass.load_settings(self.path), {"transparency": 100, "blur": glass.MAX_BLUR})
        with open(self.path, "w") as f:
            f.write("transparency = -5\nblur = -1\n")
        self.assertEqual(glass.load_settings(self.path), {"transparency": 0, "blur": 0})

    def test_garbage_is_ignored(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("transparency = 'lots'\nblur = [1]\n")
        self.assertEqual(glass.load_settings(self.path), {"transparency": None, "blur": None})
        with open(self.path, "w") as f:
            f.write("this is [not toml")
        self.assertEqual(glass.load_settings(self.path), {"transparency": None, "blur": None})

    def test_save_leaves_no_temp_file(self):
        glass.save_settings({"transparency": 1, "blur": 2}, self.path)
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["gui.toml"])

    def test_shell_extension_can_read_what_we_write(self):
        # extension.js parses the file with this exact pattern
        glass.save_settings({"transparency": 55, "blur": 24}, self.path)
        with open(self.path) as f:
            m = re.search(r"^\s*blur\s*=\s*(\d+)", f.read(), re.M)
        self.assertEqual(m and int(m.group(1)), 24)


class Look(unittest.TestCase):
    def test_without_blur_the_window_stays_solid(self):
        for setting in (None, 0, 55, 100):
            self.assertIsNone(glass.effective_transparency(setting, blur_active=False))
        css = glass.glass_css(None)
        self.assertNotIn("alpha(", css)
        self.assertIn("@window_bg_color", css)

    def test_with_blur_the_setting_is_used(self):
        self.assertEqual(glass.effective_transparency(None, blur_active=True), glass.DEFAULT_TRANSPARENCY)
        self.assertEqual(glass.effective_transparency(80, blur_active=True), 80)
        self.assertEqual(glass.effective_transparency(0, blur_active=True), 0)

    def test_more_transparency_means_less_opacity(self):
        def alphas(t):
            return [float(a) for a in re.findall(r"alpha\(@\w+, ([0-9.]+)\)", glass.glass_css(t))]
        lo, hi = alphas(0), alphas(100)
        self.assertEqual(len(lo), 2)
        self.assertTrue(all(a > b for a, b in zip(lo, hi)))
        self.assertTrue(all(0 < a <= 1 for a in lo + hi))
        self.assertEqual(lo[0], 0.92)  # the window tint is almost solid at 0


class Installer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.dst = os.path.join(self.dir.name, "ext")
        patcher = mock.patch.object(glass, "EXT_DST", self.dst)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _fake_run(self, current):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            out = current if cmd[:2] == ["gsettings", "get"] else ""
            return subprocess.CompletedProcess(cmd, 0, out, "")
        return calls, run

    def test_the_extension_ships_in_the_project(self):
        for name in ("metadata.json", "extension.js"):
            self.assertTrue(os.path.isfile(os.path.join(glass.EXT_SRC, name)), name)

    def test_copies_and_appends_to_enabled_extensions(self):
        calls, run = self._fake_run("['ubuntu-dock@ubuntu.com', 'ding@rastersoft.com']\n")
        with mock.patch.object(subprocess, "run", run):
            self.assertIsNone(glass.install_extension())
        self.assertTrue(os.path.isfile(os.path.join(self.dst, "extension.js")))
        sets = [c for c in calls if c[:2] == ["gsettings", "set"]]
        self.assertEqual(len(sets), 1)
        self.assertEqual(sets[0][-1], f"['ubuntu-dock@ubuntu.com', 'ding@rastersoft.com', '{glass.EXT_UUID}']")

    def test_handles_an_empty_list(self):
        calls, run = self._fake_run("@as []\n")
        with mock.patch.object(subprocess, "run", run):
            self.assertIsNone(glass.install_extension())
        self.assertEqual([c for c in calls if c[:2] == ["gsettings", "set"]][0][-1], f"['{glass.EXT_UUID}']")

    def test_is_idempotent(self):
        calls, run = self._fake_run(f"['{glass.EXT_UUID}']\n")
        with mock.patch.object(subprocess, "run", run):
            self.assertIsNone(glass.install_extension())
        self.assertFalse([c for c in calls if c[:2] == ["gsettings", "set"]])

    def test_reports_failure_instead_of_raising(self):
        def run(cmd, **kw):
            raise FileNotFoundError("gsettings")
        with mock.patch.object(subprocess, "run", run):
            self.assertIn("gsettings", glass.install_extension())

    def test_state_without_the_shell(self):
        def run(cmd, **kw):
            raise FileNotFoundError("gdbus")
        with mock.patch.object(subprocess, "run", run):
            with mock.patch.object(glass, "shell_major", return_value=46), \
                    mock.patch.object(glass, "supported_shells", return_value=[46]):
                self.assertEqual(glass.blur_state(), "missing")
            with mock.patch.object(glass, "shell_major", return_value=None):
                self.assertEqual(glass.blur_state(), "unsupported")
            os.makedirs(self.dst)
            self.assertEqual(glass.blur_state(), "pending")

    def test_state_from_the_shell(self):
        def reply(text):
            return lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, text, "")
        with mock.patch.object(subprocess, "run", reply("({'uuid': <'x'>, 'state': <1.0>},)")):
            self.assertEqual(glass.blur_state(), "active")
        for state, expected in ((2, "off"), (3, "error"), (4, "outdated"), (6, "off")):
            with mock.patch.object(subprocess, "run", reply("({'uuid': <'x'>, 'state': <%d.0>},)" % state)):
                self.assertEqual(glass.blur_state(), expected, state)
        with mock.patch.object(subprocess, "run", reply("({},)")), \
                mock.patch.object(glass, "shell_major", return_value=46), \
                mock.patch.object(glass, "supported_shells", return_value=[46]):
            self.assertEqual(glass.blur_state(), "missing")

    def test_the_shell_is_asked_on_its_own_name(self):
        # "org.gnome.Shell.Extensions" is not always owned by the Shell; asking it can start an unrelated process.
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "({'state': <1.0>},)", "")
        with mock.patch.object(subprocess, "run", run):
            self.assertEqual(glass.blur_state(), "active")
        cmd = calls[0]
        self.assertEqual(cmd[cmd.index("--dest") + 1], "org.gnome.Shell")
        self.assertEqual(cmd[cmd.index("--object-path") + 1], "/org/gnome/Shell")
        self.assertIn("org.gnome.Shell.Extensions.GetExtensionInfo", cmd)


if __name__ == "__main__":
    unittest.main()
