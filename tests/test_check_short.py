"""Tests for the checker. They make tiny test videos, then clean them up."""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_short.py"
TMP = ROOT / "tests" / "tmp"
FRAMES = TMP / "frames"


def make(name, size="1080x1920", seconds=4, audio=True, extra=()):
    path = TMP / name
    command = ["ffmpeg", "-v", "error", "-nostdin", "-y",
               "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=10:duration={seconds}"]
    if audio:
        command += ["-f", "lavfi", "-i", f"sine=duration={seconds}", "-c:a", "aac"]
    subprocess.run([*command, "-c:v", "mpeg4", *extra, str(path)], check=True)
    return path


def check(video, *flags, env=None):
    return subprocess.run([sys.executable, str(SCRIPT), str(video), "--frames-dir", str(FRAMES), *flags],
                          capture_output=True, text=True, env=env)


class CheckerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)
        TMP.mkdir(parents=True)
        cls.good = make("good.mp4")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(TMP, ignore_errors=True)

    def assert_result(self, result, code, *lines):
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        for line in lines:
            self.assertIn(line, output)
        self.assertNotIn("Traceback", output)
        self.assertNotIn(str(ROOT), output)  # Reports must not leak folder paths.

    def test_good_video_passes_twice_with_same_report_and_five_frames(self):
        first, second = check(self.good), check(self.good)
        self.assert_result(first, 0, "RESULT: PASS")
        self.assertEqual(first.stdout, second.stdout)
        frames = list(FRAMES.glob("*.jpg"))
        self.assertEqual(len(frames), 5)
        self.assertEqual(len({f.read_bytes() for f in frames}), 5, "frames should all differ")

    def test_small_vertical_video_fails_only_resolution(self):
        self.assert_result(check(make("small.mp4", "720x1280")), 1,
                           "[FAIL] Resolution: 720x1280", "[PASS] Aspect ratio")

    def test_landscape_fails_resolution_and_aspect(self):
        self.assert_result(check(make("wide.mp4", "1920x1080")), 1,
                           "[FAIL] Resolution", "[FAIL] Aspect ratio")

    def test_stretched_pixels_fail_aspect(self):
        video = make("stretched.mp4", extra=("-vf", "setsar=2"))
        self.assert_result(check(video), 1, "[PASS] Resolution", "[FAIL] Aspect ratio")

    def test_sideways_phone_video_passes(self):
        wide, turned = make("sideways.mp4", "1920x1080"), TMP / "turned.mp4"
        made = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-display_rotation", "90",
                               "-i", str(wide), "-c", "copy", str(turned)])
        if made.returncode:
            self.skipTest("this ffmpeg is too old to make a rotated test video")
        self.assert_result(check(turned), 0, "[PASS] Resolution: 1080x1920")

    def test_silent_video_fails_unless_allowed(self):
        silent = make("silent.mp4", audio=False)
        self.assert_result(check(silent), 1, "[FAIL] Audio track")
        self.assert_result(check(silent, "--allow-silent"), 0, "RESULT: PASS")

    def test_duration_limits(self):
        self.assert_result(check(self.good, "--max-duration", "3.5"), 1, "[FAIL] Duration")
        self.assert_result(check(self.good, "--min-duration", "10"), 1, "[FAIL] Duration")

    def test_audio_longer_than_picture_still_gets_end_frame(self):
        video = make("long_audio.mkv", extra=("-af", "apad=pad_dur=3"))
        self.assert_result(check(video), 0, "[PASS] Key frames")

    def test_broken_and_missing_files_give_clear_errors(self):
        broken = TMP / "broken.mp4"
        broken.write_text("not a video")
        self.assert_result(check(broken), 2, "could not read 'broken.mp4'")
        self.assert_result(check(TMP / "nope.mp4"), 2, "no file found named 'nope.mp4'")

    def test_missing_ffmpeg_gives_clear_error(self):
        self.assert_result(check(self.good, env={**os.environ, "PATH": ""}), 2,
                           "ffmpeg and ffprobe not found", "Install ffmpeg")


if __name__ == "__main__":
    unittest.main()
