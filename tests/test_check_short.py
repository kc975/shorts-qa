"""Tests for the checks on a single video."""
import json
import os
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import CUTS, ROOT, CheckerCase  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import check_short  # noqa: E402
import presets  # noqa: E402


class ReportTests(CheckerCase):
    def test_clean_video_passes_with_same_report_twice(self):
        first, second = self.check(self.good), self.check(self.good)
        self.assert_output(first, 0, "RESULT: PASS")
        self.assertEqual(first.stdout, second.stdout)
        stills = list((self.tmp / "frames").glob("shorts-qa-[1-5]-*.jpg"))
        self.assertEqual(len({f.read_bytes() for f in stills}), 5, "expected 5 different stills")
        self.assertTrue((self.tmp / "frames" / "shorts-qa-contact-sheet.png").is_file())

    def test_clean_video_json(self):
        data = self.assert_checks(self.good, "PASS")
        self.assert_near(data["cut_pacing"]["cuts"], [2, 4, 6])

    def test_broken_and_missing_files_give_clear_errors(self):
        broken = self.tmp / "broken.mp4"
        broken.write_text("not a video")
        self.assert_output(self.check(broken), 2, "could not read 'broken.mp4'")
        self.assert_output(self.check(self.tmp / "nope.mp4"), 2, "no file found named 'nope.mp4'", "drag the file")
        self.assertEqual(json.loads(self.check(broken, "--json").stdout)["result"], "ERROR")

    def test_typing_mistakes_get_a_short_answer(self):
        for words, answer in ((["my", "video.mp4"], 'put quotes around it, like "my video.mp4"'), ([], "drag the video"),
                              (["a.mp4", "--platfrom"], "unrecognized arguments: --platfrom."),
                              (["a.mp4", "--platform", "snap"], "invalid choice: 'snap'")):
            with self.subTest(words):
                run = self.check(*words)
                self.assert_output(run, 2, "ERROR: ", answer, "add --help")
                self.assertLess(len(run.stderr.splitlines()), 4, run.stderr)

    def test_a_second_run_says_it_replaces_the_first(self):
        folder = self.tmp / "twice"
        first, second = (self.check(self.good, "--frames-dir", str(folder)) for _ in range(2))
        self.assertNotIn("Replacing", first.stderr)
        self.assertIn("Replacing the results of an earlier run in the folder 'twice'", second.stderr)
        self.assert_output(second, 0)  # also checks that no folder path is shown

    def test_a_wrong_file_leaves_the_earlier_results_alone(self):
        folder = self.tmp / "kept"
        self.check(self.good, "--html", "--frames-dir", str(folder))
        before = {file.name: file.read_bytes() for file in folder.iterdir()}
        self.assertIn("shorts-qa-report.html", before)
        fake = self.tmp / "fake.mp4"
        fake.write_text("hello")
        for words in ([str(fake), "--html"], ["nope.mp4", "--html"], [str(self.tmp), "--html"], ["--diff", str(self.good), "nope.mp4"]):
            with self.subTest(words):
                run = self.check(*words, "--frames-dir", str(folder))
                self.assertEqual(run.returncode, 2)
                self.assertNotIn("Replacing", run.stderr)
                self.assertEqual({file.name: file.read_bytes() for file in folder.iterdir()}, before)

    def test_report_says_what_was_not_checked(self):
        lines = self.check(self.good).stdout.splitlines()
        start = lines.index("Not checked, so please look and listen yourself:")
        self.assertIn("Whether YouTube Shorts covers any text", lines[start + 1])
        self.assertIn("(4 pictures, from all 4 shots it found)", lines[start + 1])
        self.assertIn("Listen to the whole video once.", lines[start + 2])
        self.assertEqual(lines[start + 3], "RESULT: PASS")
        report = json.loads(self.check(self.good, "--json", "--max-duration", "5").stdout)
        self.assertIn("Anything after 5.00s", report["not_checked"][-1])
        silent = self.make("mute.mp4", sound=None)
        report = json.loads(self.check(silent, "--json", "--allow-silent").stdout)
        self.assertEqual(len(report["not_checked"]), 1, "there is no sound to listen to")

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


class ListTests(unittest.TestCase):
    def test_long_lists_are_cut_short(self):
        pairs = [[at, at + 1] for at in range(12)]
        self.assertTrue(check_short.describe(pairs).endswith("9.00s to 10.00s and 2 more"))
        self.assertNotIn("more", check_short.describe(pairs[:10]))


class ShotTests(CheckerCase):
    """One picture from every shot, so a caption in a single shot can't hide between five stills."""

    def test_moments_cover_every_shot_and_long_shots_get_more(self):
        self.assertEqual(check_short.shot_moments([2, 4], 6), ([1, 3, 5], 3, 3))
        self.assertEqual(check_short.shot_moments([], 8), ([8 / 6, 4, 8 * 5 / 6], 1, 1))
        moments, shots, covered = check_short.shot_moments(list(range(1, 60)), 60)  # 60 shots, but only 30 pictures
        self.assertEqual((len(moments), shots, covered), (30, 60, 30))
        self.assertLess(moments[0], 3)
        self.assertGreater(moments[-1], 57)

    def test_a_caption_in_one_shot_is_on_the_sheet(self):
        # White from 2.2 to 3.8 seconds, in the title area. The five stills are at 0, 2, 4, 6 and 7.9 seconds.
        video = self.make("caption.mp4", video=f"{CUTS},drawbox=x=100:y=1600:w=600:h=200:color=white:t=fill:"
                                               "enable='between(t,2.15,3.75)'")
        self.assert_checks(video, "PASS")
        sheet = self.tmp / "frames" / check_short.SHOTS_NAME
        size = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                               str(sheet)], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(size, "1488,652")  # four pictures side by side
        levels = [subprocess.run(["ffmpeg", "-v", "error", "-i", str(sheet), "-vf",
                                  f"crop=150:30:{x * 372 + 50}:550,scale=1:1,format=gray", "-f", "rawvideo", "-"],
                                 capture_output=True, check=True).stdout[0] for x in range(4)]
        self.assertEqual(max(levels), levels[1], levels)
        self.assertGreater(levels[1], 180)

    def test_old_shot_pictures_are_cleared_first(self):
        folder = self.tmp / "old-shots"
        folder.mkdir()
        (folder / check_short.SHOTS_NAME).write_text("from another video")
        with mock.patch.object(check_short, "save_shots", return_value=[]):
            args = check_short.build_parser().parse_args([str(self.good)])
            report, _ = check_short.check(self.good, folder, args)
        self.assertFalse((folder / check_short.SHOTS_NAME).exists())
        self.assertIn("pictures could not be saved", report["not_checked"][0])


class PresetShapeTests(CheckerCase):
    """Apps can ask for their own video shape and limits."""

    def test_wide_and_square_videos_pass_for_their_own_app(self):
        for platform, size, sheet in (("youtube", "1920x1080", (652, 1860)), ("square", "1080x1080", (1860, 372))):
            with self.subTest(platform=platform):
                self.assert_checks(self.make(f"{platform}.mp4", size), "PASS", "--platform", platform)
                png = (self.tmp / "frames" / "shorts-qa-contact-sheet.png").read_bytes()
                self.assertEqual(struct.unpack(">II", png[16:24]), sheet)

    def test_youtube_accepts_larger_sizes_but_other_apps_warn(self):
        youtube, square = presets.load()["youtube"], presets.load()["square"]
        for width, height, preset, status in ((3840, 2160, youtube, "PASS"), (1280, 720, youtube, "WARN"),
                                              (640, 360, youtube, "FAIL"), (2160, 2160, square, "NOTE")):
            self.assertEqual(check_short.resolution_result(width, height, True, preset)[0], status, (width, height))

    def test_bars_are_found_in_a_wide_video(self):
        bars = self.make("pillar.mp4", "1440x1080", video=f"{CUTS},pad=1920:1080:-1:-1:black")
        data = self.assert_checks(bars, "FAIL", "--platform", "youtube", black_bars="FAIL")
        self.assertEqual(data["black_bars"]["side"], "left and right")

    def test_the_apps_own_limits_are_normal_but_typed_ones_are_reported(self):
        slow = self.make("slow.mp4", "1920x1080", video="null")  # one 8 second shot
        report = json.loads(self.check(slow, "--platform", "youtube", "--json").stdout)
        self.assertEqual((report["result"], report["changed_settings"]), ("PASS", {}))
        report = json.loads(self.check(slow, "--platform", "youtube", "--json", "--max-duration", "5").stdout)
        self.assertEqual((report["result"], report["changed_settings"]), ("FAIL", {"max_duration": 5.0}))

    def test_each_vertical_app_has_its_own_longest_length(self):
        # Small and slow, so three minutes is quick to make. Only the length matters here.
        video = self.make("long.mp4", "270x480", seconds=185, video="fps=2", sound="volume=1")
        for platform, status, words in (("shorts", "FAIL", "allowed 3s to 180s"), ("tiktok", "PASS", "allowed 3s to 3600s"),
                                        ("reels", "NOTE", "won't recommend reels over 3 minutes")):
            with self.subTest(platform):
                report = json.loads(self.check(video, "--platform", platform, "--json").stdout)
                length = next(c for c in report["checks"] if c["id"] == "duration")
                self.assertEqual(length["status"], status, length)
                self.assertIn(words, length["detail"])
                self.assertEqual(report["changed_settings"], {})

    def test_wrong_shape_suggests_the_apps_that_fit(self):
        wide = self.make("wide-hint.mp4", "1920x1080")
        tall = [name for name, app in presets.load().items() if app["size"] == (1080, 1920)]  # a new app may join these
        self.assertLessEqual({"reels", "shorts", "tiktok"}, set(tall))
        self.assert_output(self.check(wide), 1, "Export in a 9:16 vertical shape", "check it with --platform youtube.")
        self.assert_output(self.check(self.good, "--platform", "youtube"), 1, "Export in a 16:9 wide shape",
                           f"check it with --platform {', '.join(tall[:-1])} or {tall[-1]}.")
        self.assertEqual(check_short.other_apps(2.35), "")


class ShapeTests(CheckerCase):
    def test_landscape_fails(self):
        self.assert_checks(self.make("wide.mp4", "1920x1080"), "FAIL", resolution="FAIL", aspect_ratio="FAIL")

    def test_vertical_video_in_another_size_only_warns(self):
        small = self.make("small.mp4", "720x1280")
        self.assert_checks(small, "WARN", resolution="WARN")
        self.assert_output(self.check(small), 0, "[PASS] Aspect ratio", "720x1280 is 9:16 but lower than 1080x1920",
                           "Fix: Set your editor's export size to 1080x1920")
        large = self.make("large.mp4", "1440x2560", seconds=4)
        self.assert_checks(large, "PASS", resolution="NOTE")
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

    def test_share_of_frames_is_close_to_the_truth(self):
        # Just over half must FAIL. With too few pictures it was rounded down to exactly half, which only warns.
        for share, status in ((0.55, "FAIL"), (0.45, "WARN")):
            with self.subTest(share):
                box = f"drawbox=w=iw:h=500:t=fill:c=black:enable='gte(t,{8 * (1 - share) - 0.05})'"
                video = self.make(f"share{share}.mp4", video=f"{CUTS},{box},{box.replace('w=iw', 'y=1420:w=iw')}")
                data = self.assert_checks(video, status, black_bars=status)
                self.assertAlmostEqual(data["black_bars"]["share_of_frames"], share, delta=0.02)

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
        self.assert_checks(black, "FAIL", black_bars="FAIL", cut_pacing="NOTE", black_scenes="WARN")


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

    def test_the_default_track_is_measured_even_if_it_is_not_first(self):
        # The first track can be heard, but players start with the second one, which is silent.
        video = self.tmp / "tracks.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(self.good), "-f", "lavfi", "-i",
                        "anullsrc=duration=8", "-map", "0:v", "-map", "0:a", "-map", "1:a", "-c:v", "copy", "-c:a",
                        "aac", "-disposition:a:0", "0", "-disposition:a:1", "default", str(video)], check=True)
        self.assert_checks(video, "FAIL", loudness="FAIL", dead_air="SKIP")

    def test_very_quiet_sound_warns_unless_allowed(self):
        # The tone is about -18 LUFS. The limit is -20, so one clip is just inside and two are outside.
        self.assert_checks(self.make("soft.mp4", sound="volume=-1dB"), "PASS")
        self.assert_checks(self.make("low.mp4", sound="volume=-5dB"), "WARN", loudness="WARN")
        self.assert_output(self.check(self.tmp / "low.mp4"), 0, "Loudness: quiet, ", "Turn the sound up.")
        video = self.make("faint.mp4", sound="volume=-14dB")
        data = self.assert_checks(video, "WARN", loudness="WARN")
        self.assertAlmostEqual(data["loudness"]["lufs"], -32, delta=1.5)
        self.assert_output(self.check(video), 0, "very quiet, ", "If it is quiet on purpose, leave it.")
        self.assert_checks(video, "PASS", "--allow-silent")

    def test_one_tiny_sound_is_not_given_a_loudness_it_does_not_have(self):
        video = self.make("blip.mp4", sound="atrim=end=0.3")
        data = {c["id"]: c for c in json.loads(self.check(video, "--json").stdout)["checks"]}
        self.assertIsNone(data["loudness"]["data"]["lufs"])
        self.assertEqual(data["dead_air"]["status"], "WARN")
        self.assertNotIn("LUFS", data["loudness"]["detail"])

    def test_one_channel_is_as_loud_as_the_same_sound_on_two(self):
        levels = [self.assert_checks(self.make(f"{name}.mp4", sound=f"aformat=channel_layouts=mono{more}"), "PASS")
                  ["loudness"]["lufs"] for name, more in (("mono", ""), ("stereo", ",pan=stereo|c0=c0|c1=c0"))]
        self.assertAlmostEqual(*levels, delta=0.3)

    def test_sound_that_goes_on_without_a_picture_warns(self):
        for name, picture, result in (("ring.mp4", 7.5, "PASS"), ("lost.mp4", 5, "WARN")):
            with self.subTest(name):
                video = self.make(name, video=f"{CUTS},trim=end={picture}")
                expected = {} if result == "PASS" else {"duration": "WARN"}
                self.assert_checks(video, result, **expected)
        self.assert_output(self.check(video), 0, "but the picture stops at 5.00s and the sound goes on")

    def test_clipping_warns(self):
        video = self.make("loud.mp4", sound="volume=40")
        self.assert_checks(video, "WARN", loudness="WARN")
        self.assert_output(self.check(video), 0, "peaks are cut off and may crackle", "before you export")

    def test_loud_sound_that_only_touches_the_top_passes(self):
        # Only about five samples reach 0 dB. Nobody can hear that, but the old check called it distorted.
        video = self.make("full.mov", sound="aeval='if(between(t,3,3.0001),pow(-1,n),val(0))'", codec="pcm_s16le")
        data = self.assert_checks(video, "PASS")["loudness"]
        self.assertGreaterEqual(data["peak_db"], check_short.CLIP_DB)
        self.assertGreater(data["clipped_share"], 0)

    def test_left_and_right_problems_warn(self):
        for name, pan, words in (("right", "c0=c0|c1=0*c0", "the right side is silent"),
                                 ("left", "c0=0*c0|c1=c0", "the left side is silent"),
                                 ("weak", "c0=c0|c1=0.1*c0", "the right side is 20 dB quieter"),
                                 ("cancel", "c0=c0|c1=-1*c0", "cancel each other out")):
            with self.subTest(name):
                video = self.make(f"side-{name}.mp4", sound=f"volume=6dB,pan=stereo|{pan}")
                self.assert_checks(video, "WARN", audio_track="WARN")
                self.assert_output(self.check(video), 0, words, "set the voice to mono or centre it")

    def test_normal_stereo_passes(self):
        # A sound that leans to one side, and two different sounds, are ordinary mixing choices.
        for name, sound in (("lean", "volume=6dB,pan=stereo|c0=c0|c1=0.4*c0"),
                            ("two", "asplit[a][b];[b]afreqshift=shift=200[c];[a][c]join=inputs=2:channel_layout=stereo")):
            with self.subTest(name):
                self.assert_checks(self.make(f"{name}.mp4", sound=sound), "PASS")

    def test_part_that_is_much_quieter_gets_a_note_with_times(self):
        video = self.make("line.mp4", sound="volume=enable='between(t,3,6)':volume=-16dB")
        data = self.assert_checks(video, "PASS", loudness="NOTE")["loudness"]
        self.assert_near(data["quiet_parts"][0], [3, 6], 0.4)
        self.assert_output(self.check(video), 0, "much quieter than the rest at ")
        # A silent gap already has its own warning, so it is not listed twice.
        gap = self.make("gap2.mp4", sound="volume=enable='between(t,3,5)':volume=0")
        self.assertEqual(self.assert_checks(gap, "WARN", dead_air="WARN")["loudness"]["quiet_parts"], [])

    def test_phone_quality_sound_warns(self):
        video = self.make("phone.mp4", sound="aresample=8000")
        self.assert_checks(video, "WARN", audio_track="WARN")
        self.assert_output(self.check(video), 0, "only 8000 Hz", "44100 or 48000 Hz")


class MovementTests(CheckerCase):
    def test_long_static_shot_warns_with_timestamps(self):
        # Holds the frame at 2s for 5 extra seconds, then carries on.
        video = self.make("static.mp4", video=f"{CUTS},setpts='if(gt(N,20),PTS+5/TB,PTS)',fps=10,trim=end=11", seconds=11)
        data = self.assert_checks(video, "WARN", frozen_picture="WARN", cut_pacing="NOTE")  # 3.7s per shot
        self.assert_near(data["frozen_picture"]["stretches"][0], [2, 7])

    def test_still_image_frozen_to_the_end_warns(self):
        video = self.make("photo.mp4", video="loop=loop=-1:size=1,trim=end=8")
        data = self.assert_checks(video, "WARN", frozen_picture="WARN", cut_pacing="NOTE")
        self.assert_near(data["frozen_picture"]["stretches"][0], [0, 8])

    def test_a_still_part_counts_from_exactly_the_limit(self):
        # The last picture stays up for one more moment after it starts, which used to be missed at the very end.
        bars, moving = "smptebars=size=1080x1920:rate=10:duration=", "testsrc2=size=1080x1920:rate=10:duration=3"
        for name, seconds, result in (("limit", 4, "WARN"), ("under", 3.8, "PASS")):
            for place, order in (("end", "[a][b]"), ("start", "[b][a]")):
                with self.subTest(name, place=place):
                    video = self.make(f"{name}-{place}.mp4", video="null", seconds=seconds + 3,
                                      picture=f"{moving}[a];{bars}{seconds}[b];{order}concat=n=2,format=yuv420p")
                    found = {c["id"]: c for c in json.loads(self.check(video, "--json").stdout)["checks"]}
                    self.assertEqual(found["frozen_picture"]["status"], result, found["frozen_picture"])
                    if result == "WARN":
                        start = 3 if place == "end" else 0
                        self.assert_near(found["frozen_picture"]["data"]["stretches"][0], [start, start + 4], 0.05)

    def test_moving_shot_without_cuts_is_not_called_frozen(self):
        data = self.assert_checks(self.make("one_shot.mp4", video="null"), "PASS", cut_pacing="NOTE")
        self.assertEqual(data["cut_pacing"]["cuts"], [])

    def test_slow_pacing_is_only_a_note_and_the_label_says_why(self):
        for length, label, expected in ((3, "PASS", {}), (4, "NOTE", {"cut_pacing": "NOTE"})):
            with self.subTest(f"{length}s shots"):
                video = self.make(f"shots{length}.mp4", seconds=length * 3,
                                  video=f"negate=enable='lt(mod(t,{length * 2}),{length})'")
                self.assert_checks(video, "PASS", **expected)
                self.assert_output(self.check(video), 0, f"[{label}] Cut pacing: about {length}.0s per shot, "
                                                         "2 cuts found (slow above 3s)")

    def test_pacing_is_judged_on_the_number_shown(self):
        for seconds, status in ((3.04, "PASS"), (3.06, "NOTE"), (3.96, "NOTE"), (1, "PASS")):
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
        self.assert_output(self.check(self.tmp / "flashes.mp4"), 0, "3 cuts found, not counting flashes or changing light (slow")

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

    def test_a_lamp_that_goes_out_is_not_a_cut(self):
        # The room gets darker for a second and then bright again, but it stays the same shot.
        video = self.make("lamp.mp4", seconds=6, video="colorchannelmixer=rr=0.5:gg=0.5:bb=0.5:enable='between(t,1.95,2.95)'",
                          picture="testsrc2=size=1080x1920:rate=30:duration=6,eq=brightness=0.3")
        run = self.check(video, "--json")
        data = {c["id"]: c["data"] for c in json.loads(run.stdout)["checks"]}["cut_pacing"]
        self.assertEqual(data["cuts"], [], run.stdout)
        self.assert_near(data["ignored_flashes"], [2, 3], 0.05)
        self.assertIn("from the only shot", run.stdout)

    def test_a_cut_into_movement_counts_once(self):
        # The new shot jumps sideways in its second picture, so ffmpeg reports two jumps for the one cut.
        video = self.make("moving.mp4", seconds=4, video="null", picture=(
            "testsrc2=size=1080x1920:rate=30:duration=2[a];"
            "smptebars=size=1400x1920:rate=30:duration=2,crop=1080:1920:'if(eq(n,0),0,110)':0[b];[a][b]concat=n=2,format=yuv420p"))
        data = {c["id"]: c["data"] for c in json.loads(self.check(video, "--json").stdout)["checks"]}["cut_pacing"]
        self.assert_near(data["cuts"], [2], 0.02)

    def test_what_counts_as_the_same_shot(self):
        room, other = bytes([40, 160, 90, 200] * 144), bytes([160, 40, 200, 90] * 144)
        dark = bytes(value // 2 for value in room)
        moved = bytes([40, 160, 200, 90] * 144)  # half of it still matches
        self.assertTrue(check_short.is_light_change([room, dark], 1))
        self.assertFalse(check_short.is_light_change([room, other], 1), "another picture")
        self.assertFalse(check_short.is_light_change([room, room], 1), "a jump between two similar shots is a cut")
        self.assertTrue(check_short.is_echo([other, room, room], [1, 2], 2))
        self.assertFalse(check_short.is_echo([other, room, room], [2], 2), "no cut just before it")
        self.assertFalse(check_short.is_echo([room, other, room], [1, 2], 2), "back to another shot")
        self.assertFalse(check_short.is_echo([other, room, moved], [1, 2], 2), "too different")

    def test_a_similar_picture_without_a_flash_is_still_a_cut(self):
        dim, bright = bytes([10, 60] * 288), bytes([110, 160] * 288)
        times = [n / 10 for n in range(10)]
        self.assertTrue(check_short.is_flash([dim] * 5 + [bright] + [dim] * 4, times, 5))
        self.assertFalse(check_short.is_flash([dim] * 5 + [bright] * 5, times, 5), "the light stayed on")
        self.assertFalse(check_short.is_flash([dim] * 10, times, 5), "the light never changed")


class GlitchTests(CheckerCase):
    """Empty strips along one side, and black blocks that flicker."""

    # A bright, busy picture at 30 frames a second, so single pictures really are brief.
    BRIGHT = "testsrc2=size=1080x1920:rate=30:duration=6,eq=brightness=0.3"

    def glitches(self, name, video="null", picture=BRIGHT):
        clip = self.make(name, video=video, picture=picture, seconds=6)
        report = json.loads(self.check(clip, "--json").stdout)
        return next(c for c in report["checks"] if c["id"] == "glitches")

    def box(self, where, when="1", color="0x161616"):
        return f"drawbox={where}:color={color}:t=fill:enable='{when}'"

    def assert_clean(self, name, video="null", picture=BRIGHT):
        found = self.glitches(name, video, picture)
        self.assertEqual((found["status"], found["data"]["stretches"]), ("PASS", []), found)

    def test_strip_on_one_side_warns_with_times(self):
        for side, where in (("bottom", "y=1584:w=iw:h=336"), ("top", "w=iw:h=336"),
                            ("left", "w=190:h=ih"), ("right", "x=890:w=190:h=ih")):
            with self.subTest(side):
                found = self.glitches(f"strip-{side}.mp4", self.box(where, "between(t,1.99,3.99)"))
                self.assertEqual(found["status"], "WARN", found)
                self.assertEqual(list(found["data"]["strips"]), [side])
                self.assert_near(found["data"]["stretches"][0], [2, 4], 0.1)
                self.assertIn(f"empty dark strip at the {side} at 2.00s to 4.00s", found["detail"])
                self.assertIn("fill any empty strip", found["fix"])

    def test_flickering_black_block_warns_with_times(self):
        blinks = "+".join(f"eq(n,{n})" for n in (90, 92, 93, 95, 97))  # five of eight pictures from 3s
        found = self.glitches("slab.mp4", self.box("w=650:h=900", blinks, "black"))
        self.assertEqual(found["status"], "WARN", found)
        self.assertEqual(len(found["data"]["slabs"]), 1, found)
        self.assert_near(found["data"]["slabs"][0], [3, 3.27], 0.05)
        self.assertIn("black block flickers at 3.00s", found["detail"])

    def test_clean_video_and_strip_that_is_always_there_pass(self):
        self.assert_clean("clean.mp4")
        self.assert_clean("always.mp4", self.box("y=1584:w=iw:h=336"))

    def test_caption_band_passes(self):
        letters = [self.box(f"x={x}:y=1460:w=60:h=150", "between(t,2,4)", "white") for x in range(30, 1050, 120)]
        self.assert_clean("caption.mp4", ",".join([self.box("y=1344:w=iw:h=576", "between(t,2,4)"), *letters]))

    def test_band_that_is_usually_there_passes_while_it_is_empty(self):
        band = self.box("y=1344:w=iw:h=576")
        letters = [self.box(f"x={x}:y=1460:w=60:h=150", "lt(t,4)", "white") for x in range(30, 1050, 120)]
        self.assert_clean("captioned.mp4", ",".join([band, *letters]))
        self.assert_clean("dark-above.mp4", f"{self.box('w=iw:h=1344', 'lt(t,4)')},{band}")

    def test_title_on_a_dark_chart_passes(self):
        # The background gets slowly lighter, and a wide title looks like the start of a picture.
        parts = [("w=iw:h=ih", "0x090909"), ("y=330:w=iw:h=1590", "0x1c1c1c"), ("x=30:y=370:w=1020:h=180", "white"),
                 ("x=150:y=800:w=250:h=600", "0xff5040"), ("x=600:y=1250:w=250:h=150", "0xffc040")]
        self.assert_clean("chart.mp4", ",".join(self.box(where, "between(t,2,4)", color) for where, color in parts))

    def test_darker_shot_and_flashes_pass(self):
        self.assert_clean("darker.mp4", "eq=brightness=-0.5:enable='gte(t,3)'")
        for color in ("black", "white"):
            with self.subTest(color):
                self.assert_clean(f"strobe-{color}.mp4", self.box("w=iw:h=ih", "eq(n,60)+eq(n,62)+eq(n,64)", color))
        # Only the lower half is bright, so a blink to black changes just that half.
        self.assert_clean("half.mp4", self.box("w=iw:h=ih", "eq(n,60)", "black"),
                          "color=black:size=1080x1920:rate=30:duration=6,"
                          "drawbox=y=960:w=iw:h=960:color=gray:t=fill")

    def test_dark_object_crossing_passes(self):
        for name, step in (("slow", 12), ("fast", 150), ("very-fast", 300), ("fastest", 500)):  # pixels moved in each picture
            with self.subTest(name):
                self.assert_clean(f"{name}.mp4", picture=(
                    f"{self.BRIGHT}[a];color=black:size=450x800:rate=30[b];"
                    f"[a][b]overlay=shortest=1:x='mod(n*{step},W+w)-w':y=500"))


class BlackSceneTests(CheckerCase):
    def black(self, name, start, end):
        return self.make(name, video=f"{CUTS},drawbox=t=fill:color=black:enable='between(t,{start - 0.05},{end - 0.05})'")

    def test_black_scene_warns_with_timestamps(self):
        video = self.black("hole.mp4", 3, 5)
        data = self.assert_checks(video, "WARN", black_scenes="WARN")
        self.assert_near(data["black_scenes"]["stretches"][0], [3, 5])
        self.assert_checks(video, "PASS", "--max-black", "2.5")

    def test_black_opening_warns_sooner_than_other_black(self):
        for length, result, expected in ((1.5, "WARN", {"black_scenes": "WARN"}), (0.5, "WARN", {"black_scenes": "WARN"}),
                                         (0.4, "PASS", {})):
            with self.subTest(length):
                self.assert_checks(self.black(f"late{length}.mp4", 0, length), result, **expected)
        self.assert_output(self.check(self.tmp / "late0.5.mp4"), 0, "completely black at 0.00s to 0.50s",
                           "Cut the black off the start")

    def test_quick_dip_and_normal_ending_pass(self):
        self.assert_checks(self.black("dip.mp4", 3, 3.6), "PASS")
        self.assert_checks(self.black("end.mp4", 6.5, 9), "PASS")

    def test_long_black_ending_warns_once_not_twice(self):
        data = self.assert_checks(self.black("tail.mp4", 3, 9), "WARN", black_scenes="WARN")
        self.assertEqual(data["frozen_picture"]["stretches"], [])

    def test_small_light_in_the_dark_is_not_black(self):
        video = self.make("light.mp4", picture="color=black:size=1080x1920:rate=10:duration=8",
                          video="drawbox=x=500:y=900:w=60:h=60:color=white:t=fill")
        report = json.loads(self.check(video, "--json").stdout)
        self.assertEqual(next(c["status"] for c in report["checks"] if c["id"] == "black_scenes"), "PASS")


class FirstFrameTests(CheckerCase):
    def first_frame(self, video, *flags):
        run = self.check(video, "--json", "--check-first-frame", *flags)
        self.assertNotIn("Traceback", run.stdout + run.stderr)
        report = json.loads(run.stdout)
        self.assertTrue(report["changed_settings"]["check_first_frame"])
        frame = next(c for c in report["checks"] if c["id"] == "first_frame")
        return run, report, frame

    def test_normal_picture_passes(self):
        run, _, frame = self.first_frame(self.good)
        self.assert_output(run, 0, "PASS")
        self.assertEqual(frame["status"], "PASS")
        self.assertEqual(frame["data"]["first_visible_seconds"], 0)

    def test_black_opening_warns_with_time_and_trim_fix(self):
        video = self.make("black_start.mp4", video=(
            f"{CUTS},drawbox=t=fill:color=black:enable='lt(t,0.5)'"))
        run, report, frame = self.first_frame(video)
        self.assert_output(run, 0, "WARN")
        self.assertEqual(report["result"], "WARN")
        self.assertEqual(frame["status"], "WARN")
        self.assertAlmostEqual(frame["data"]["first_visible_seconds"], 0.5, delta=0.1)
        self.assertIn(f"{frame['data']['first_visible_seconds']:.2f}s", frame["detail"])
        self.assertIn("Trim", frame["fix"])

    def test_one_black_frame_warns_even_with_bar_check_off(self):
        video = self.make("one_black_frame.mp4", video=(
            f"{CUTS},drawbox=t=fill:color=black:enable='lt(t,0.05)'"))
        run, report, frame = self.first_frame(video, "--bar-check", "off")
        self.assert_output(run, 0, "WARN")
        checks = {c["id"]: c["status"] for c in report["checks"]}
        self.assertEqual(checks["black_bars"], "SKIP")
        self.assertEqual(checks["black_scenes"], "PASS")
        self.assertEqual(frame["status"], "WARN")
        self.assertAlmostEqual(frame["data"]["first_visible_seconds"], 0.1, delta=0.05)

    def test_dark_but_visible_picture_passes(self):
        picture = "color=black:size=108x192:rate=10:duration=8"
        light = "18+160*exp(-(pow(X-54-30*sin(T),2)+pow(Y-96-40*cos(T),2))/500)"
        video = self.make("first_dark_lamp.mp4", picture=picture,
                          video=f"geq=lum='{light}':cb=128:cr=128,scale=1080:1920,setsar=1")
        _, _, frame = self.first_frame(video)
        self.assertEqual(frame["status"], "PASS")

    def test_all_black_warns_for_first_frame_not_fails(self):
        video = self.make("all_black_start.mp4", picture="color=black:size=1080x1920:rate=10:duration=8",
                          video="null")
        run, _, frame = self.first_frame(video)
        self.assert_output(run, 1, "FAIL")  # The existing black-bars check independently fails.
        self.assertEqual(frame["status"], "WARN")
        self.assertIsNone(frame["data"]["first_visible_seconds"])
        self.assertIn("no non-black picture", frame["detail"])

    def test_missing_frame_metadata_never_passes(self):
        for levels, times in (([], []), ([], [0])):
            with self.subTest(levels=levels, times=times):
                status, detail, data = check_short.first_frame_result(levels, times)
                self.assertEqual(status, "WARN")
                self.assertIn("could not determine", detail)
                self.assertIsNone(data["first_visible_seconds"])

    def test_default_reports_do_not_include_the_check(self):
        report = json.loads(self.check(self.good, "--json").stdout)
        self.assertNotIn("first_frame", [c["id"] for c in report["checks"]])
        self.assertNotIn("check_first_frame", report["changed_settings"])
        self.assertNotIn("First frame:", self.check(self.good).stdout)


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
