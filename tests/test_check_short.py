"""Tests for the checks on a single video."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import CUTS, ROOT, CheckerCase  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import check_short  # noqa: E402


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
                           "ffmpeg and ffprobe not found", "Install ffmpeg", "https://ffmpeg.org/download.html")

    def test_missing_ffmpeg_shows_the_command_for_this_computer(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for system, words in check_short.INSTALL_FFMPEG.items():
            command = words.split(": ")[1]
            self.assertIn(f"`{command}`", readme)
            with mock.patch.object(sys, "platform", system), mock.patch("shutil.which", return_value=None):
                with self.assertRaisesRegex(check_short.CannotCheck, command):
                    check_short.find_tools()


class ShapeTests(CheckerCase):
    def test_landscape_fails(self):
        self.assert_checks(self.make("wide.mp4", "1920x1080"), "FAIL", resolution="FAIL", aspect_ratio="FAIL")

    def test_vertical_video_in_another_size_only_warns(self):
        small = self.make("small.mp4", "720x1280")
        self.assert_checks(small, "WARN", resolution="WARN")
        self.assert_output(self.check(small), 0, "[PASS] Aspect ratio", "720x1280 is 9:16 but lower than 1080x1920",
                           "Fix: Set your editor's export size to 1080x1920")
        large = self.make("large.mp4", "1440x2560", seconds=4)
        self.assert_checks(large, "WARN", resolution="WARN")
        self.assertIn("higher than 1080x1920", self.check(large).stdout)

    def test_video_stretched_to_the_right_shape_warns(self):
        video = self.make("squeezed.mp4", "1440x1920", video=f"{CUTS},setsar=3/4")
        self.assert_checks(video, "WARN", resolution="WARN")
        self.assertIn("stored as 1440x1920 and stretched to 9:16", self.check(video).stdout)

    def test_tiny_vertical_video_fails_only_resolution(self):
        self.assert_checks(self.make("tiny.mp4", "540x960"), "FAIL", resolution="FAIL")

    def test_nearly_vertical_shape_still_fails(self):
        self.assert_checks(self.make("portrait.mp4", "1080x1350"), "FAIL", resolution="FAIL", aspect_ratio="FAIL")

    def test_stretched_pixels_fail_only_aspect(self):
        self.assert_checks(self.make("stretched.mp4", video=f"{CUTS},setsar=2"), "FAIL", aspect_ratio="FAIL")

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
    def test_dark_footage_with_real_bars_still_fails(self):
        video = self.make("dim_letter.mp4", video=(
            f"{CUTS},eq=brightness=-0.35:contrast=0.6,scale=1080:608,pad=1080:1920:-1:-1:black,setsar=1"))
        self.assertEqual(self.black_bars(video)[0], "FAIL")

    def test_centred_text_on_black_only_warns(self):
        for name, letters in (("narrow", range(240, 800, 80)), ("wide", range(40, 1000, 80))):
            # Each "letter" is an E: one upright stroke and three bars, 60 pixels wide.
            boxes = [f"drawbox=x={x}:y={y}:w={w}:h={h}:color=white:t=fill" for x in letters
                     for y, w, h in ((900, 14, 100), (900, 60, 14), (943, 60, 14), (986, 60, 14))]
            video = self.make(f"text_{name}.mp4", picture="color=black:size=1080x1920:rate=10:duration=8",
                              video=",".join(boxes))
            status, report = self.black_bars(video)
            self.assertEqual(status, "WARN", report)
            self.assertIn("black background", json.dumps(report))
        self.assertEqual(self.black_bars(video, "--bar-check", "strict")[0], "FAIL")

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
            status, report = self.black_bars(video)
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
        data = self.assert_checks(video, "WARN", frozen_picture="WARN", cut_pacing="WARN")  # 3.7s per shot
        self.assert_near(data["frozen_picture"]["stretches"][0], [2, 7])

    def test_still_image_frozen_to_the_end_warns(self):
        video = self.make("photo.mp4", video="loop=loop=-1:size=1,trim=end=8")
        data = self.assert_checks(video, "WARN", frozen_picture="WARN", cut_pacing="WARN")
        self.assert_near(data["frozen_picture"]["stretches"][0], [0, 8])

    def test_moving_shot_without_cuts_is_not_called_frozen(self):
        data = self.assert_checks(self.make("one_shot.mp4", video="null"), "WARN", cut_pacing="WARN")
        self.assertEqual(data["cut_pacing"]["cuts"], [])

    def test_slow_pacing_warns_and_the_label_says_why(self):
        for length, result, expected in ((3, "PASS", {}), (4, "WARN", {"cut_pacing": "WARN"})):
            with self.subTest(f"{length}s shots"):
                video = self.make(f"shots{length}.mp4", seconds=length * 3,
                                  video=f"negate=enable='lt(mod(t,{length * 2}),{length})'")
                self.assert_checks(video, result, **expected)
                self.assert_output(self.check(video), 0, f"[{result}] Cut pacing: about {length}.0s per shot, "
                                                         "2 cuts found (slow above 3s)")

    def test_pacing_is_judged_on_the_number_shown(self):
        for seconds, status in ((3.04, "PASS"), (3.06, "WARN"), (3.96, "WARN"), (1, "PASS")):
            self.assertEqual(check_short.pacing_result([], [], seconds)[0], status, seconds)

    def flash(self, start, end, light=1, color="white"):
        return f"drawbox=t=fill:color={color}@{light}:enable='between(t,{start - 0.05},{end - 0.05})'"

    def test_flashes_are_not_cuts(self):
        # One picture of pure white, three pictures of fading light, and a black blink that jumps twice.
        flashes = ",".join([self.flash(1, 1.1), self.flash(3, 3.1, 0.8), self.flash(3.1, 3.2, 0.5),
                            self.flash(3.2, 3.3, 0.2), self.flash(5, 5.2, color="black")])
        data = self.assert_checks(self.make("flashes.mp4", video=f"{CUTS},{flashes}"), "PASS")["cut_pacing"]
        self.assert_near(data["cuts"], [2, 4, 6], 0.01)
        self.assertEqual({round(at) for at in data["ignored_flashes"]}, {1, 3, 5})
        self.assertAlmostEqual(max(data["ignored_flashes"]), 5.2, delta=0.01)
        self.assert_output(self.check(self.tmp / "flashes.mp4"), 0, "3 cuts found, not counting brief flashes (slow")

    def test_cut_hidden_by_a_flash_still_counts(self):
        data = self.assert_checks(self.make("hidden.mp4", video=f"{CUTS},{self.flash(4, 4.1)}"), "PASS")["cut_pacing"]
        self.assertEqual({round(at) for at in data["cuts"]}, {2, 4, 6})
        self.assertEqual(data["ignored_flashes"], [])

    def test_quick_cutaway_to_another_shot_is_not_a_flash(self):
        # Two pictures of a brighter, completely different shot, then back to the first one.
        video = self.make("cutaway.mp4", video="null", picture=(
            "testsrc2=size=1080x1920:rate=10:duration=8[a];mandelbrot=size=1080x1920:rate=10,"
            "eq=brightness=0.3[b];[a][b]overlay=shortest=1:enable='between(mod(t,2),0.95,1.15)'"))
        data = self.assert_checks(video, "PASS")["cut_pacing"]
        self.assertEqual({round(at) for at in data["cuts"]}, {1, 3, 5, 7})
        self.assertEqual(data["ignored_flashes"], [])

    def test_a_similar_picture_without_a_flash_is_still_a_cut(self):
        dim, bright = bytes([10, 60] * 288), bytes([110, 160] * 288)
        times = [n / 10 for n in range(10)]
        self.assertTrue(check_short.is_flash([dim] * 5 + [bright] + [dim] * 4, times, 5))
        self.assertFalse(check_short.is_flash([dim] * 5 + [bright] * 5, times, 5), "the light stayed on")
        self.assertFalse(check_short.is_flash([dim] * 10, times, 5), "the light never changed")


class BlackEndingTests(CheckerCase):
    def end_light(self):
        """Return the average brightness of the saved end still."""
        return check_short.light(subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(self.tmp / "frames" / "shorts-qa-5-end.jpg"), "-vf",
             "scale=18:32,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout)

    def key_frames(self, video, *flags):
        report = json.loads(self.check(video, "--json", *flags).stdout)
        return next(c for c in report["checks"] if c["id"] == "key_frames")

    def test_end_still_is_from_before_the_black(self):
        for name, video, clear, black in (
                ("hard.mp4", "drawbox=t=fill:color=black:enable='gte(t,6.95)'", 6.9, 7),
                ("fade.mp4", "fade=out:st=6.2:d=1", 6.4, 7.2)):
            with self.subTest(name):
                found = self.key_frames(self.make(name, video=f"{CUTS},{video}"))
                self.assertEqual(found["status"], "PASS")
                self.assertAlmostEqual(found["data"]["black_from"], black, delta=0.15)
                self.assertAlmostEqual(float(found["detail"].rsplit("from ", 1)[1].rstrip("s)")), clear, delta=0.15)
                self.assertGreater(self.end_light(), 60)

    def test_other_endings_keep_the_normal_end_still(self):
        card = self.make("card.mp4", video="drawbox=t=fill:color=black:enable='gte(t,6.95)',"
                                           "drawbox=x=400:y=900:w=280:h=60:t=fill:color=white:enable='gte(t,6.95)'")
        thin = self.make("thin.mp4", video="drawbox=t=fill:color=black:enable='gte(t,6.95)',"
                                           "drawbox=x=200:y=900:w=680:h=4:t=fill:color=white:enable='gte(t,6.95)'")
        blink = self.make("blink.mp4", video="drawbox=t=fill:color=black:enable='between(t,6.45,7.45)'")
        long = self.make("long.mp4", video="drawbox=t=fill:color=black:enable='gte(t,3)'")
        for video, flags in ((self.good, ()), (card, ()), (thin, ()), (long, ()),
                             (blink, ("--max-duration", "7"))):  # the scan stops in the black, before the real end
            with self.subTest(video.name, flags=flags):
                found = self.key_frames(video, *flags)
                self.assertIsNone(found["data"]["black_from"])
                self.assertEqual(found["detail"], "5 stills and 1 safe-zone sheet saved")

    def test_picture_that_starts_after_the_sound(self):
        # A dark shot, a bright one, then black. The picture starts 2 seconds into the file.
        late = self.tmp / "late.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=10", "-itsoffset", "2",
                        "-f", "lavfi", "-i", "color=0x404040:size=1080x1920:rate=10:duration=8", "-map", "1:v", "-map", "0:a",
                        "-vf", "drawbox=t=fill:color=0xd0d0d0:enable='gte(t,7.95)',drawbox=t=fill:color=black:enable='gte(t,8.95)'",
                        "-c:v", "mpeg4", "-q:v", "3", str(late)], check=True)
        self.assertIsNotNone(self.key_frames(late)["data"]["black_from"])
        self.assertGreater(self.end_light(), 150, "the end still must be from the bright shot")

    def test_cut_off_file_that_stops_on_black_still_fails(self):
        whole, cut = self.tmp / "whole.mp4", self.tmp / "cut.mp4"
        source = self.make("source.mp4", video="drawbox=t=fill:color=black:enable='gte(t,6.25)'")
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-an", "-c", "copy", "-movflags", "+faststart",
                        str(whole)], check=True)
        places = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "packet=pos", "-of", "csv=p=0", str(whole)],
                                capture_output=True, text=True, check=True).stdout.split()
        cut.write_bytes(whole.read_bytes()[:int(places[66].strip(","))])  # stops at 6.6s of 8s, already black
        self.assert_output(self.check(cut, "--allow-silent"), 1,
                           "[FAIL] Key frames: could not save", "shorts-qa-5-end.jpg")


if __name__ == "__main__":
    unittest.main()
