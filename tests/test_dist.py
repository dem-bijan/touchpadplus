"""The single-file installer built by make-dist.sh: it must run from a file and from a pipe (curl | bash), unpack
without installing, and refuse to run when the download is cut short or altered."""
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEEDED = ("bash", "tar", "gzip", "base64", "sha256sum", "mktemp")


@unittest.skipUnless(all(shutil.which(c) for c in NEEDED), "needs bash and coreutils")
class SingleFileInstaller(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="tpp-dist-")
        cls.file = os.path.join(cls.dir, "touchpadplus-installer.sh")
        build = subprocess.run(["bash", os.path.join(ROOT, "make-dist.sh")], capture_output=True, text=True,
                               env={**os.environ, "DIST_OUT": cls.file})
        assert build.returncode == 0, build.stdout + build.stderr
        with open(cls.file, "rb") as f:
            cls.data = f.read()
        with open(os.path.join(ROOT, "touchpadplus", "__init__.py")) as f:
            cls.version = f.read().split('__version__ = "')[1].split('"')[0]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def run_bash(self, *args, stdin=None, script=None):
        return subprocess.run(["bash", *args], input=stdin, capture_output=True, timeout=60,
                              cwd=self.dir, env={**os.environ, "TMPDIR": self.dir})

    def test_it_is_plain_text(self):
        self.data.decode("ascii")

    def test_runs_from_a_file(self):
        r = self.run_bash(self.file, "--version")
        self.assertEqual((r.returncode, r.stdout.decode().strip()), (0, self.version), r.stderr)

    def test_runs_from_a_pipe_like_curl(self):
        r = self.run_bash("-s", "--", "--version", stdin=self.data)
        self.assertEqual((r.returncode, r.stdout.decode().strip()), (0, self.version), r.stderr)

    def test_runs_through_process_substitution(self):
        r = subprocess.run(["bash", "-c", 'bash <(cat "$1") --version', "x", self.file], capture_output=True,
                           timeout=60, stdin=subprocess.DEVNULL, env={**os.environ, "TMPDIR": self.dir})
        self.assertEqual((r.returncode, r.stdout.decode().strip()), (0, self.version), r.stderr)

    def test_extract_unpacks_the_code_and_the_license(self):
        dest = os.path.join(self.dir, "unpacked")
        r = self.run_bash("-s", "--", "--extract", dest, stdin=self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel in ("install.sh", "touchpadplus/__init__.py", "LICENSE", "docs/how-it-works.md"):
            self.assertTrue(os.path.exists(os.path.join(dest, rel)), rel)
        self.assertFalse(os.path.exists(os.path.join(dest, "touchpadplus", "win")), "Windows code is not for Linux")

    def test_a_download_cut_in_the_app_data_is_refused(self):
        r = self.run_bash("-s", "--", "--version", stdin=self.data[:30000])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(b"damaged", r.stderr)

    def test_a_download_cut_in_the_script_part_runs_nothing(self):
        r = self.run_bash("-s", "--", "--version", stdin=self.data[:1800])
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, b"")

    def test_an_altered_file_is_refused(self):
        marker = b"__TOUCHPADPLUS_PAYLOAD__\n"
        head, _, body = self.data.partition(marker)
        flipped = body[:200] + (b"B" if body[200:201] != b"B" else b"C") + body[201:]
        r = self.run_bash("-s", "--", "--version", stdin=head + marker + flipped)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, b"")

    def test_no_temporary_folder_is_left_behind(self):
        before = set(os.listdir(self.dir))
        self.run_bash("-s", "--", "--version", stdin=self.data)
        self.assertEqual(set(os.listdir(self.dir)), before)


if __name__ == "__main__":
    unittest.main()
