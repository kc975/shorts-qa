"""Shared helpers for the tests. They make tiny test videos, then delete them.

Each group uses its own temporary folder, so groups can run at the same time.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_short.py"
TMP_PARENT = ROOT / "tests" / "tmp"
CUTS = "negate=enable='lt(mod(t,4),2)'"  # flips the colours every 2 seconds, like a hard cut


class CheckerCase(unittest.TestCase):
    """Shared helpers. It holds no tests itself."""

    @classmethod
    def setUpClass(cls):
        TMP_PARENT.mkdir(exist_ok=True)
        cls.tmp = Path(tempfile.mkdtemp(dir=TMP_PARENT))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        cls.good = cls.make("good.mp4")

    @classmethod
    def make(cls, name, size="1080x1920", seconds=8, video=CUTS, sound="anull", picture=None, codec="aac"):
        """Make a clip. sound=None leaves out the audio track."""
        path = cls.tmp / name
        picture = picture or f"testsrc2=size={size}:rate=10:duration={seconds}"
        command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", picture]
        if sound:
            command += ["-f", "lavfi", "-i", f"sine=duration={seconds}", "-af", sound, "-c:a", codec]
        subprocess.run([*command, "-vf", video, "-c:v", "mpeg4", "-q:v", "3", str(path)], check=True)
        return path

    def check(self, *arguments, env=None):
        return subprocess.run([sys.executable, str(SCRIPT), "--frames-dir", str(self.tmp / "frames"),
                               *map(str, arguments)], capture_output=True, text=True, env=env)

    def assert_output(self, result, code, *lines):
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        for line in lines:
            self.assertIn(line, output)
        self.assertNotIn("Traceback", output)
        self.assertNotIn(str(ROOT), output)  # Reports must not leak folder paths.

    def assert_checks(self, video, result, *flags, **expected):
        """Run in JSON mode. Every check not named in `expected` must be PASS."""
        run = self.check(video, "--json", *flags)
        self.assert_output(run, 1 if result == "FAIL" else 0)
        report = json.loads(run.stdout)
        found = {c["id"]: c["status"] for c in report["checks"] if c["status"] != "PASS"}
        self.assertEqual(found, expected, run.stdout)
        self.assertEqual(report["result"], result)
        return {c["id"]: c["data"] for c in report["checks"]}

    def assert_near(self, actual, expected, delta=0.25):
        self.assertEqual(len(actual), len(expected), actual)
        for got, wanted in zip(actual, expected):
            self.assertAlmostEqual(got, wanted, delta=delta)

    def black_bars(self, video, *flags):
        """Return the black bars status and the full report."""
        report = json.loads(self.check(video, "--json", *flags).stdout)
        return next(c["status"] for c in report["checks"] if c["id"] == "black_bars"), report
