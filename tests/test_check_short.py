"""Tests for the checker. They make tiny test videos, then delete them.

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
    def make(cls, name, size="1080x1920", seconds=8, video=CUTS, sound="anull", picture=None):
        """Make a clip. sound=None leaves out the audio track."""
        path = cls.tmp / name
        picture = picture or f"testsrc2=size={size}:rate=10:duration={seconds}"
        command = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", picture]
        if sound:
            command += ["-f", "lavfi", "-i", f"sine=duration={seconds}", "-af", sound, "-c:a", "aac"]
        subprocess.run([*command, "-vf", video, "-c:v", "mpeg4", "-q:v", "3", str(path)], check=True)
        return path

    def check(self, video, *flags, env=None):
        return subprocess.run([sys.executable, str(SCRIPT), str(video), "--frames-dir", str(self.tmp / "frames"), *flags],
                              capture_output=True, text=True, env=env)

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


class ReportTests(CheckerCase):
    def test_clean_video_passes_with_same_report_twice(self):
        first, second = self.check(self.good), self.check(self.good)
        self.assert_output(first, 0, "RESULT: PASS")
        self.assertEqual(first.stdout, second.stdout)
        stills = list((self.tmp / "frames").glob("*.jpg"))
        self.assertEqual(len({f.read_bytes() for f in stills}), 5, "expected 5 different stills")
        self.assertTrue((self.tmp / "frames" / "shorts-qa-contact-sheet.png").is_file())

    def test_clean_video_json(self):
        data = self.assert_checks(self.good, "PASS")
        self.assert_near(data["cut_pacing"]["cuts"], [2, 4, 6])

    def test_broken_and_missing_files_give_clear_errors(self):
        broken = self.tmp / "broken.mp4"
        broken.write_text("not a video")
        self.assert_output(self.check(broken), 2, "could not read 'broken.mp4'")
        self.assert_output(self.check(self.tmp / "nope.mp4"), 2, "no file found named 'nope.mp4'")
        self.assertEqual(json.loads(self.check(broken, "--json").stdout)["result"], "ERROR")

    def test_missing_ffmpeg_gives_clear_error(self):
        self.assert_output(self.check(self.good, env={**os.environ, "PATH": ""}), 2,
                           "ffmpeg and ffprobe not found", "Install ffmpeg")


class ShapeTests(CheckerCase):
    def test_landscape_fails(self):
        self.assert_checks(self.make("wide.mp4", "1920x1080"), "FAIL", resolution="FAIL", aspect_ratio="FAIL")

    def test_small_vertical_video_fails_only_resolution(self):
        self.assert_checks(self.make("small.mp4", "720x1280"), "FAIL", resolution="FAIL")

    def test_stretched_pixels_fail_only_aspect(self):
        self.assert_checks(self.make("stretched.mp4", video=f"{CUTS},setsar=2"), "FAIL", aspect_ratio="FAIL")

    def test_sideways_phone_video_passes(self):
        wide, turned = self.make("sideways.mp4", "1920x1080"), self.tmp / "turned.mp4"
        made = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-display_rotation", "90",
                               "-i", str(wide), "-c", "copy", str(turned)])
        if made.returncode:
            self.skipTest("this ffmpeg is too old to make a rotated test video")
        self.assert_checks(turned, "PASS")

    def test_duration_limits(self):
        self.assert_checks(self.good, "FAIL", "--max-duration", "7", duration="FAIL")
        self.assert_checks(self.good, "FAIL", "--min-duration", "10", duration="FAIL")


class BarTests(CheckerCase):
    def test_letterbox_and_pillarbox_fail(self):
        letter = self.make("letter.mp4", video=f"{CUTS},scale=1080:608,pad=1080:1920:-1:-1:black,setsar=1")
        data = self.assert_checks(letter, "FAIL", black_bars="FAIL")
        self.assertAlmostEqual(data["black_bars"]["covered"], 0.68, delta=0.03)
        pillar = self.make("pillar.mp4", video=f"{CUTS},scale=800:1920,pad=1080:1920:-1:-1:black,setsar=1")
        self.assert_checks(pillar, "FAIL", black_bars="FAIL")

    def test_bars_in_part_of_the_video_warn(self):
        box = "drawbox=w=iw:h=500:t=fill:c=black:enable='lt(t,2)'"
        video = self.make("part.mp4", video=f"{CUTS},{box},{box.replace('w=iw', 'y=1420:w=iw')}")
        self.assert_checks(video, "WARN", black_bars="WARN")

    def test_dark_bottom_edge_is_not_a_bar(self):
        dark = self.make("dark.mp4", video=f"{CUTS},drawbox=y=1500:w=iw:h=420:t=fill:c=black")
        self.assert_checks(dark, "PASS")

    def test_bar_check_can_be_tuned_and_the_report_says_so(self):
        letter = self.make("tuned.mp4", video=f"{CUTS},scale=1080:1720,pad=1080:1920:-1:-1:black,setsar=1")
        self.assert_checks(letter, "FAIL", black_bars="FAIL")
        self.assert_checks(letter, "PASS", "--min-bar", "8")
        self.assert_checks(letter, "PASS", "--bar-check", "off", black_bars="SKIP")
        self.assertIn("Changed settings: bar-check = off", self.check(letter, "--bar-check", "off").stdout)

    def test_all_black_picture_fails(self):
        black = self.make("black.mp4", picture="color=black:size=1080x1920:rate=10:duration=8", video="null")
        self.assert_checks(black, "FAIL", black_bars="FAIL", cut_pacing="WARN", frozen_picture="WARN")


class DarkSceneTests(CheckerCase):
    def bars_status(self, video, *flags):
        report = json.loads(self.check(video, "--json", *flags).stdout)
        return {c["id"]: c["status"] for c in report["checks"]}["black_bars"], report

    def test_dark_footage_with_real_bars_still_fails(self):
        video = self.make("dim_letter.mp4", video=(
            f"{CUTS},eq=brightness=-0.35:contrast=0.6,scale=1080:608,pad=1080:1920:-1:-1:black,setsar=1"))
        self.assertEqual(self.bars_status(video)[0], "FAIL")

    def test_centred_text_on_black_only_warns(self):
        for name, letters in (("narrow", range(240, 800, 80)), ("wide", range(40, 1000, 80))):
            # Each "letter" is an E: one upright stroke and three bars, 60 pixels wide.
            boxes = [f"drawbox=x={x}:y={y}:w={w}:h={h}:color=white:t=fill" for x in letters
                     for y, w, h in ((900, 14, 100), (900, 60, 14), (943, 60, 14), (986, 60, 14))]
            video = self.make(f"text_{name}.mp4", picture="color=black:size=1080x1920:rate=10:duration=8",
                              video=",".join(boxes))
            status, report = self.bars_status(video)
            self.assertEqual(status, "WARN", report)
            self.assertIn("black background", json.dumps(report))
        self.assertEqual(self.bars_status(video, "--bar-check", "strict")[0], "FAIL")

    def test_centred_picture_on_black_only_warns(self):
        video = self.make("card.mp4", video=f"{CUTS},scale=720:720,pad=1080:1920:-1:-1:black,setsar=1")
        self.assert_checks(video, "WARN", black_bars="WARN")

    def test_moody_scenes_do_not_fail(self):
        # Made small and enlarged, because drawing light pixel by pixel is slow.
        small = "color=black:size=108x192:rate=10:duration=8"
        scenes = {
            "glow": "20+150*exp(-pow((Y-96)/30,2))",                       # soft band, holds still
            "lamp": "18+160*exp(-(pow(X-54-30*sin(T),2)+pow(Y-96-40*cos(T),2))/500)",  # moving light
            "grain": "30+25*random(1)+60*exp(-pow((Y-96)/40,2))",            # noisy night footage
        }
        for name, light in scenes.items():
            video = self.make(f"{name}.mp4", picture=small,
                              video=f"geq=lum='{light}':cb=128:cr=128,scale=1080:1920,setsar=1")
            status, report = self.bars_status(video)
            self.assertIn(status, ("PASS", "WARN"), (name, report))


class SoundTests(CheckerCase):
    def test_silent_gap_warns_with_timestamps(self):
        video = self.make("gap.mp4", sound="volume=enable='between(t,3,5)':volume=0")
        data = self.assert_checks(video, "WARN", dead_air="WARN")
        self.assert_near(data["dead_air"]["gaps"][0], [3, 5])
        self.assert_checks(video, "PASS", "--max-silence", "2.5")

    def test_audio_that_ends_early_counts_as_dead_air(self):
        video = self.make("early.mp4", sound="atrim=end=5")
        data = self.assert_checks(video, "WARN", dead_air="WARN")
        self.assert_near(data["dead_air"]["gaps"][0], [5, 8])

    def test_near_silent_track_fails_unless_allowed(self):
        video = self.make("quiet.mp4", sound="volume=0.002")
        self.assert_checks(video, "FAIL", loudness="FAIL", dead_air="SKIP")
        self.assert_checks(video, "PASS", "--allow-silent", loudness="SKIP", dead_air="SKIP")

    def test_missing_audio_fails_unless_allowed(self):
        video = self.make("silent.mp4", sound=None)
        self.assert_checks(video, "FAIL", audio_track="FAIL", loudness="SKIP", dead_air="SKIP")
        self.assert_checks(video, "PASS", "--allow-silent", audio_track="SKIP", loudness="SKIP", dead_air="SKIP")

    def test_clipping_warns(self):
        self.assert_checks(self.make("loud.mp4", sound="volume=40"), "WARN", loudness="WARN")


class MovementTests(CheckerCase):
    def test_long_static_shot_warns_with_timestamps(self):
        # Holds the frame at 2s for 5 extra seconds, then carries on.
        video = self.make("static.mp4", video=f"{CUTS},loop=loop=50:size=1:start=20,trim=end=11", seconds=11)
        data = self.assert_checks(video, "WARN", frozen_picture="WARN")
        self.assert_near(data["frozen_picture"]["stretches"][0], [2, 7])

    def test_still_image_frozen_to_the_end_warns(self):
        video = self.make("photo.mp4", video="loop=loop=-1:size=1,trim=end=8")
        data = self.assert_checks(video, "WARN", frozen_picture="WARN", cut_pacing="WARN")
        self.assert_near(data["frozen_picture"]["stretches"][0], [0, 8])

    def test_moving_shot_without_cuts_is_not_called_frozen(self):
        data = self.assert_checks(self.make("one_shot.mp4", video="null"), "WARN", cut_pacing="WARN")
        self.assertEqual(data["cut_pacing"]["cuts"], [])


if __name__ == "__main__":
    unittest.main()
