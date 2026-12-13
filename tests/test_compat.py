import os
import tempfile
import unittest

from touchpadplus import compat, config

EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.example.toml")

SAMPLES = [
    'device = "/dev/input/event5"\n[gestures]\nengage = 0.015\nleave_extra = 0.08\n[right]\naction = "volume"\nlock = true\n',
    "transparency = 55\nblur = 24\n",
    '# comment\nkey = "a # not a comment" # a real comment\nn = 1_000\nf = -2.5e-3\nb = false\narr = [1, 2, "x"]\n',
    "[a.b]\nx = 'literal \\n'\n[c]\ny = \"tab\\there \\\"quoted\\\"\"\n",
    "",
]


class FallbackParser(unittest.TestCase):
    def test_matches_the_real_toml_parser(self):
        try:
            import tomllib
        except ModuleNotFoundError:
            self.skipTest("no tomllib on this Python; the fallback is what runs here")
        with open(EXAMPLE) as f:
            samples = SAMPLES + [f.read()]
        for text in samples:
            self.assertEqual(compat._parse_flat(text), tomllib.loads(text), text)

    def test_reads_our_own_files(self):
        data = compat._parse_flat(
            'device = "/dev/input/event5"\n[gestures]\nengage = 0.015\n[right]\naction = "volume"\nlock = false\n')
        self.assertEqual(data, {"device": "/dev/input/event5", "gestures": {"engage": 0.015},
                                "right": {"action": "volume", "lock": False}})

    def test_malformed_input_is_an_error_not_garbage(self):
        for bad in ("[unclosed\nx = 1\n", "x =\n", "x = nonsense\n", "just words\n", 'x = "no end\n'):
            with self.assertRaises(compat.TOMLDecodeError, msg=bad):
                compat._parse_flat(bad)

    def test_a_saved_config_round_trips_without_tomllib(self):
        cfg, _ = config.load("/nonexistent")
        cfg.edges["bottom"].action = "volume"
        cfg.edges["bottom"].units_per_pad = 55
        cfg.edges["right"].lock = False
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.toml")
            config.save(cfg, "/dev/input/event9", path)
            saved = open(path).read()
            self.assertEqual(compat._parse_flat(saved)["bottom"]["action"], "volume")
            real = compat.tomllib
            compat.tomllib = None  # force the fallback even where tomllib exists
            try:
                again, device = config.load(path)
            finally:
                compat.tomllib = real
        self.assertEqual(device, "/dev/input/event9")
        self.assertEqual((again.edges["bottom"].action, again.edges["bottom"].units_per_pad, again.edges["right"].lock),
                         ("volume", 55.0, False))

    def test_load_reports_unreadable_and_malformed_files(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(OSError):
                compat.load(os.path.join(d, "missing.toml"))
            path = os.path.join(d, "bad.toml")
            with open(path, "wb") as f:
                f.write(b"\xff\xfe not utf-8")
            with self.assertRaises(compat.TOMLDecodeError):
                compat.load(path)


class SnapEnvironment(unittest.TestCase):
    def test_snap_settings_are_removed(self):
        env = {"GSETTINGS_SCHEMA_DIR": "/home/me/snap/code/280/.local/share/glib-2.0/schemas",
               "XDG_DATA_DIRS": "/home/me/snap/code/280/.local/share:/snap/code/280/usr/share:/usr/share/gnome:/usr/share"}
        compat.sanitize_snap_env(env)
        self.assertNotIn("GSETTINGS_SCHEMA_DIR", env)
        self.assertEqual(env["XDG_DATA_DIRS"], "/usr/share/gnome:/usr/share")

    def test_a_normal_environment_is_left_alone(self):
        env = {"GSETTINGS_SCHEMA_DIR": "/opt/schemas", "XDG_DATA_DIRS": "/usr/share:/snap/x/share"}
        compat.sanitize_snap_env(env)
        self.assertEqual(env, {"GSETTINGS_SCHEMA_DIR": "/opt/schemas", "XDG_DATA_DIRS": "/usr/share:/snap/x/share"})

    def test_all_snap_paths_still_leaves_usable_defaults(self):
        env = {"GSETTINGS_SCHEMA_DIR": "/snap/code/1/schemas", "XDG_DATA_DIRS": "/snap/code/1/usr/share"}
        compat.sanitize_snap_env(env)
        self.assertEqual(env["XDG_DATA_DIRS"], "/usr/local/share:/usr/share")


if __name__ == "__main__":
    unittest.main()
