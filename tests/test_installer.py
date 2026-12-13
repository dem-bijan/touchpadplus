"""Runs install.sh for real, into a throwaway HOME, with every step that would touch the machine switched off."""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(ROOT, "install.sh")
SAFE = ["--yes", "--no-deps", "--no-system", "--no-service", "--no-extension"]


@unittest.skipUnless(shutil.which("bash") and shutil.which("python3"), "needs bash and python3")
class Installer(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.h = self.home.name
        self.env = {"PATH": os.environ["PATH"], "HOME": self.h, "GSETTINGS_BACKEND": "memory", "LANG": "C.UTF-8"}

    def run_install(self, *args, script=INSTALL):
        return subprocess.run(["bash", script, *args], env=self.env, cwd=self.h, capture_output=True, text=True,
                              timeout=120)

    def path(self, *parts):
        return os.path.join(self.h, *parts)

    def test_install_puts_everything_in_place(self):
        r = self.run_install(*SAFE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        prefix = self.path(".local/share/touchpadplus")
        for rel in ("touchpadplus/__init__.py", "bin/touchpadplus", "packaging/setup-system.sh",
                    "packaging/70-touchpadplus.rules", "gnome-extension/touchpadplus-glass@touchpadplus/extension.js",
                    "install.sh", "config.example.toml"):
            self.assertTrue(os.path.exists(os.path.join(prefix, rel)), rel)
        for name in ("touchpadplus", "touchpadplus-uninstall"):
            self.assertTrue(os.access(self.path(".local/bin", name), os.X_OK), name)
        v = subprocess.run([self.path(".local/bin/touchpadplus"), "--version"], env=self.env, capture_output=True, text=True)
        self.assertRegex(v.stdout, r"touchpadplus \d+\.\d+")

    def test_an_old_symlink_install_is_replaced_without_editing_the_original(self):
        original = self.path("project", "bin", "touchpadplus")
        os.makedirs(os.path.dirname(original))
        with open(original, "w") as f:
            f.write("ORIGINAL\n")
        os.makedirs(self.path(".local/bin"))
        os.symlink(original, self.path(".local/bin/touchpadplus"))
        r = self.run_install(*SAFE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(original) as f:
            self.assertEqual(f.read(), "ORIGINAL\n")  # not written through the symlink
        self.assertFalse(os.path.islink(self.path(".local/bin/touchpadplus")))

    def test_running_it_twice_is_the_same_as_once(self):
        def files():
            return sorted(os.path.join(d, f) for d, _, fs in os.walk(self.h) for f in fs
                          if "__pycache__" not in d and not f.endswith(".cache"))
        self.assertEqual(self.run_install(*SAFE).returncode, 0)
        first = files()
        r = self.run_install(*SAFE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(files(), first)

    def test_uninstall_removes_it_and_keeps_settings_unless_purged(self):
        self.assertEqual(self.run_install(*SAFE).returncode, 0)
        os.makedirs(self.path(".config/touchpadplus"), exist_ok=True)
        with open(self.path(".config/touchpadplus/config.toml"), "w") as f:
            f.write("[right]\naction = \"volume\"\n")
        r = subprocess.run([self.path(".local/bin/touchpadplus-uninstall"), *SAFE[:1], "--no-system", "--no-service",
                            "--no-extension"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.path(".local/share/touchpadplus")))
        self.assertFalse(os.path.exists(self.path(".local/bin/touchpadplus")))
        self.assertTrue(os.path.exists(self.path(".config/touchpadplus/config.toml")))
        # and --purge removes the settings as well
        self.assertEqual(self.run_install(*SAFE).returncode, 0)
        subprocess.run([self.path(".local/bin/touchpadplus-uninstall"), "--yes", "--purge", "--no-system",
                        "--no-service", "--no-extension"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertFalse(os.path.exists(self.path(".config/touchpadplus")))

    def test_uninstall_never_deletes_a_developer_checkout(self):
        checkout = self.path("checkout")
        shutil.copytree(ROOT, checkout, ignore=shutil.ignore_patterns(".git", "__pycache__", "dist"))
        r = self.run_install(*SAFE, "--link", script=os.path.join(checkout, "install.sh"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_install(*SAFE, "--uninstall", script=os.path.join(checkout, "install.sh"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(os.path.join(checkout, "touchpadplus", "__init__.py")))
        self.assertTrue(os.path.exists(os.path.join(checkout, "install.sh")))

    def test_bad_options_fail_clearly(self):
        r = self.run_install("--frobnicate")
        self.assertEqual(r.returncode, 1)
        self.assertIn("unknown option", r.stderr)
        r = self.run_install("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--uninstall", r.stdout)


if __name__ == "__main__":
    unittest.main()
