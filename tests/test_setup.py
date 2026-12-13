import contextlib
import errno
import io
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from touchpadplus import actions, device, doctor, glass, manage, service


class Quiet(unittest.TestCase):
    """The commands under test print their reports; keep them out of the test output."""

    def setUp(self):
        cm = contextlib.redirect_stdout(io.StringIO())
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)


class Unit(unittest.TestCase):
    def test_unit_has_what_systemd_needs(self):
        text = service.unit_text("/usr/bin/python3", "/home/me/.local/share/touchpadplus")
        self.assertIn('ExecStart="/usr/bin/python3" -m touchpadplus', text)
        self.assertIn("WorkingDirectory=/home/me/.local/share/touchpadplus", text)
        self.assertIn("WantedBy=default.target", text)
        self.assertIn("Restart=on-failure", text)

    def test_awkward_paths_are_quoted_for_systemd(self):
        text = service.unit_text('/opt/my python/bin/python3', "/home/me/50%/a b$c")
        self.assertIn('ExecStart="/opt/my python/bin/python3" -m touchpadplus', text)
        self.assertIn('Environment=PYTHONPATH="/home/me/50%%/a b$$c"', text)
        self.assertIn("WorkingDirectory=/home/me/50%%/a b$c", text)

    def test_unit_passes_systemd_analyze(self):
        if not any(os.access(os.path.join(p, "systemd-analyze"), os.X_OK) for p in os.environ["PATH"].split(":")):
            self.skipTest("no systemd-analyze")
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "touchpadplus.service")
            with open(path, "w") as f:
                f.write(service.unit_text("/usr/bin/python3", d))
            r = subprocess.run(["systemd-analyze", "--user", "verify", path], capture_output=True, text=True)
        self.assertNotIn("Unknown key", r.stderr + r.stdout)
        self.assertNotIn("Unknown section", r.stderr + r.stdout)

    def test_write_and_remove_leave_no_trace(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}):
            path = service.write_unit("/usr/bin/python3", "/x")
            self.assertEqual(path, os.path.join(d, "systemd", "user", "touchpadplus.service"))
            self.assertTrue(os.path.exists(path))
            with mock.patch.object(service, "available", return_value=False):
                service.remove()
            self.assertFalse(os.path.exists(path))

    def test_remove_does_nothing_when_we_never_installed_a_unit(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}), \
                mock.patch.object(service, "systemctl") as systemctl:
            service.remove()
        systemctl.assert_not_called()  # must never stop a service of that name that is not ours

    def test_enable_reports_errors_as_text(self):
        failed = subprocess.CompletedProcess([], 1, "", "Failed to connect to bus")
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}), \
                mock.patch.object(service, "systemctl", return_value=failed):
            self.assertEqual(service.enable("/usr/bin/python3", "/x"), "Failed to connect to bus")
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}), \
                mock.patch.object(service, "systemctl", return_value=None):
            self.assertEqual(service.enable("/usr/bin/python3", "/x"), "systemctl not found")


class FindTouchpad(unittest.TestCase):
    def test_permission_denied_is_told_apart_from_no_touchpad(self):
        with mock.patch.object(device.glob, "glob", return_value=["/dev/input/event0"]), \
                mock.patch.object(device.os, "open", side_effect=PermissionError(errno.EACCES, "denied")):
            with self.assertRaises(device.NoTouchpad) as ctx:
                device.find_touchpad()
        self.assertTrue(ctx.exception.denied)
        self.assertIn("permission denied", str(ctx.exception))

    def test_no_devices_at_all(self):
        with mock.patch.object(device.glob, "glob", return_value=[]):
            with self.assertRaises(device.NoTouchpad) as ctx:
                device.find_touchpad()
        self.assertFalse(ctx.exception.denied)

    def test_an_explicit_path_is_trusted(self):
        self.assertEqual(device.find_touchpad("/dev/input/event9"), "/dev/input/event9")


def fake_run(table):
    """Replacement for actions._run: `table` maps a command prefix to (exit code, stdout)."""
    def run(*cmd, **_kw):
        for prefix, (code, out) in table.items():
            if cmd[:len(prefix)] == prefix:
                return subprocess.CompletedProcess(cmd, code, out, "")
        return subprocess.CompletedProcess(cmd, 1, "", "unexpected: " + " ".join(cmd))
    return run


class Doctor(Quiet):
    def test_touchpad_ok(self):
        pad = mock.Mock(name_="x", path="/dev/input/event5")
        pad.name, pad.path = "Dell Touchpad", "/dev/input/event5"
        with mock.patch.object(device, "Touchpad", return_value=pad):
            res = doctor.check_touchpad()
        self.assertEqual(res.status, doctor.OK)
        self.assertIn("Dell Touchpad", res.detail)
        pad.close.assert_called_once()

    def test_touchpad_permission_problem_points_at_the_installer(self):
        with mock.patch.object(device, "Touchpad", side_effect=device.NoTouchpad("permission denied", denied=True)):
            res = doctor.check_touchpad()
        self.assertEqual(res.status, doctor.FAIL)
        self.assertIn("installer", res.hint)

    def test_pointer_lock_states(self):
        with mock.patch.object(os.path, "exists", return_value=False):
            self.assertEqual(doctor.check_pointer_lock().status, doctor.WARN)
        with mock.patch.object(os.path, "exists", return_value=True), mock.patch.object(os, "access", return_value=False):
            res = doctor.check_pointer_lock()
        self.assertEqual(res.status, doctor.WARN)
        self.assertIn("setup-system", res.hint)
        with mock.patch.object(os.path, "exists", return_value=True), mock.patch.object(os, "access", return_value=True):
            self.assertEqual(doctor.check_pointer_lock().status, doctor.OK)

    def test_volume_prefers_wpctl_then_pactl_then_warns(self):
        with mock.patch.object(doctor.shutil, "which", lambda n: f"/usr/bin/{n}"), \
                mock.patch.object(actions, "_run", fake_run({("wpctl",): (0, "Volume: 0.45")})):
            res = doctor.check_volume()
        self.assertEqual((res.status, res.detail), (doctor.OK, "wpctl, now 45%"))
        with mock.patch.object(doctor.shutil, "which", lambda n: "/usr/bin/pactl" if n == "pactl" else None), \
                mock.patch.object(actions, "_run", fake_run({("pactl",): (0, "Volume: front-left: 1 / 64% / 0 dB")})):
            self.assertEqual(doctor.check_volume().detail, "pactl, now 64%")
        with mock.patch.object(doctor.shutil, "which", lambda n: None):
            res = doctor.check_volume()
        self.assertEqual(res.status, doctor.WARN)
        self.assertIn("wireplumber", res.hint)

    def test_brightness_gnome_logind_and_none(self):
        gnome = {("gdbus", "call", "--session"): (0, "(<79>,)")}
        with mock.patch.object(actions, "_run", fake_run(gnome)):
            self.assertEqual(doctor.check_brightness().detail, "GNOME power service, now 79%")
        no_gnome = {("gdbus", "call", "--session"): (1, ""), ("gdbus", "call", "--system"): (0, "()")}
        with mock.patch.object(actions, "_run", fake_run(no_gnome)), \
                mock.patch.object(actions, "backlight", return_value=("intel_backlight", 60000, 120000)):
            res = doctor.check_brightness()
        self.assertEqual((res.status, res.detail), (doctor.OK, "login manager on intel_backlight, now 50%"))
        with mock.patch.object(actions, "_run", fake_run(no_gnome)), mock.patch.object(actions, "backlight", return_value=None), \
                mock.patch.object(doctor.shutil, "which", lambda n: None):
            res = doctor.check_brightness()
        self.assertEqual(res.status, doctor.WARN)
        self.assertIn("desktop PC", res.detail)

    def test_media(self):
        names = "(['org.freedesktop.DBus', 'org.mpris.MediaPlayer2.spotify'],)"
        with mock.patch.object(doctor.shutil, "which", lambda n: f"/usr/bin/{n}"), \
                mock.patch.object(actions, "_run", fake_run({("gdbus",): (0, names)})), \
                mock.patch.object(actions, "_playing_players", return_value=["org.mpris.MediaPlayer2.spotify"]):
            res = doctor.check_media()
        self.assertEqual((res.status, res.detail), (doctor.OK, "ready, playing now: spotify"))
        with mock.patch.object(doctor.shutil, "which", lambda n: None):
            self.assertEqual(doctor.check_media().status, doctor.WARN)

    def test_gui_probe_outcomes(self):
        def result(code, out="", err=""):
            return subprocess.CompletedProcess([], code, out, err)
        with mock.patch.object(doctor.subprocess, "run", return_value=result(0, "4 14 1 5\n")):
            self.assertEqual(doctor.check_gui().status, doctor.OK)
        with mock.patch.object(doctor.subprocess, "run", return_value=result(0, "4 14 1 5\n")):
            self.assertEqual(doctor.check_gui().status, doctor.OK)
        with mock.patch.object(doctor.subprocess, "run", return_value=result(0, "4 6 1 1\n")):
            self.assertEqual(doctor.check_gui().status, doctor.OK)  # the oldest supported: Ubuntu 22.04
        with mock.patch.object(doctor.subprocess, "run", return_value=result(0, "4 2 1 0\n")):
            res = doctor.check_gui()
        self.assertEqual(res.status, doctor.WARN)
        self.assertIn("too old", res.detail)
        with mock.patch.object(doctor.subprocess, "run",
                               return_value=result(1, "", "ModuleNotFoundError: No module named 'gi'")):
            self.assertIn("python3-gi", doctor.check_gui().hint)
        with mock.patch.object(doctor.subprocess, "run",
                               return_value=result(1, "", "ValueError: Namespace Adw not available for version 1")):
            self.assertIn("libadwaita", doctor.check_gui().hint)

    def test_glass_states(self):
        with mock.patch.object(glass, "shell_major", return_value=None):
            self.assertEqual(doctor.check_glass().status, doctor.INFO)
        with mock.patch.object(glass, "shell_major", return_value=99), mock.patch.object(glass, "supported_shells", return_value=[46]):
            self.assertIn("not supported", doctor.check_glass().detail)
        with mock.patch.object(glass, "shell_major", return_value=46), mock.patch.object(glass, "supported_shells", return_value=[46]):
            for state, status in (("active", doctor.OK), ("pending", doctor.INFO), ("missing", doctor.INFO),
                                  ("off", doctor.WARN), ("error", doctor.WARN)):
                with mock.patch.object(glass, "blur_state", return_value=state):
                    self.assertEqual(doctor.check_glass().status, status, state)

    def test_one_broken_check_does_not_hide_the_rest(self):
        def boom():
            raise RuntimeError("kaput")
        good = lambda: doctor.Result(doctor.OK, "Fine", "yes", "")  # noqa: E731
        results = doctor.run_checks([boom, good])
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].status, doctor.WARN)
        self.assertIn("kaput", results[0].detail)
        self.assertEqual(results[1].status, doctor.OK)

    def test_render_and_exit_code(self):
        res = [doctor.Result(doctor.OK, "Python", "3.12", ""),
               doctor.Result(doctor.WARN, "Volume", "no working audio control", "install wireplumber")]
        text = doctor.render(res)
        self.assertIn("✓ Python", text)
        self.assertIn("! Volume", text)
        self.assertIn("→ install wireplumber", text)
        self.assertIn("1 thing to look at", text)
        self.assertIn("Everything is ready.", doctor.render(res[:1]))
        with mock.patch.object(doctor, "run_checks", return_value=res):
            self.assertEqual(doctor.main([]), 0)  # a missing optional feature is not a failure
        with mock.patch.object(doctor, "run_checks", return_value=[doctor.Result(doctor.FAIL, "Touchpad", "none", "")]):
            self.assertEqual(doctor.main([]), 1)


class Manage(Quiet):
    def test_extension_is_skipped_outside_gnome(self):
        with mock.patch.object(glass, "shell_major", return_value=None), \
                mock.patch.object(glass, "install_extension") as install:
            self.assertEqual(manage.main(["extension"]), 0)
        install.assert_not_called()

    def test_extension_is_skipped_on_an_unsupported_shell(self):
        with mock.patch.object(glass, "shell_major", return_value=99), \
                mock.patch.object(glass, "supported_shells", return_value=[46]), \
                mock.patch.object(glass, "install_extension") as install:
            self.assertEqual(manage.main(["extension"]), 0)
        install.assert_not_called()

    def test_extension_installs_on_a_supported_shell_and_reports_errors(self):
        with mock.patch.object(glass, "shell_major", return_value=46), \
                mock.patch.object(glass, "supported_shells", return_value=[46]):
            with mock.patch.object(glass, "install_extension", return_value=None) as install:
                self.assertEqual(manage.main(["extension"]), 0)
            install.assert_called_once()
            with mock.patch.object(glass, "install_extension", return_value="boom"):
                self.assertEqual(manage.main(["extension"]), 1)

    def test_extension_remove(self):
        with mock.patch.object(glass, "remove_extension", return_value=None) as remove:
            self.assertEqual(manage.main(["extension", "--remove"]), 0)
        remove.assert_called_once()

    def test_service_without_a_user_session_still_writes_the_unit(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}), \
                mock.patch.object(service, "available", return_value=False):
            self.assertEqual(manage.main(["service"]), 0)
            self.assertTrue(os.path.exists(service.unit_path()))

    def test_service_restarts_when_upgrading(self):
        ok = subprocess.CompletedProcess([], 0, "", "")
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}), \
                mock.patch.object(service, "available", return_value=True), \
                mock.patch.object(service, "is_active", return_value=True), \
                mock.patch.object(service, "systemctl", return_value=ok), \
                mock.patch.object(service, "restart") as restart:
            self.assertEqual(manage.main(["service"]), 0)
        restart.assert_called_once()


class ExtensionRemoval(unittest.TestCase):
    def test_remove_drops_only_our_entry_and_deletes_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            dst = os.path.join(d, "ext")
            os.makedirs(dst)
            sets = []
            with mock.patch.object(glass, "EXT_DST", dst), \
                    mock.patch.object(glass, "_enabled_extensions", return_value=["a@b", glass.EXT_UUID, "c@d"]), \
                    mock.patch.object(glass, "_set_enabled_extensions", sets.append):
                self.assertIsNone(glass.remove_extension())
            self.assertEqual(sets, [["a@b", "c@d"]])
            self.assertFalse(os.path.exists(dst))

    def test_metadata_declares_the_supported_shells(self):
        self.assertTrue(glass.supported_shells())
        self.assertTrue(all(isinstance(v, int) for v in glass.supported_shells()))


if __name__ == "__main__":
    unittest.main()
