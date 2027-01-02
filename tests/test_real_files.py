"""Tests for awkward files: rotated clips, odd names, and damaged or wrong files."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import CUTS, ROOT, CheckerCase  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import check_short  # noqa: E402
import html_report  # noqa: E402

FRAMES = [f"shorts-qa-{i}-{name}.jpg" for i, name in enumerate(check_short.FRAME_NAMES, 1)]


def ffmpeg(*arguments):
    return subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, arguments)],
                          capture_output=True, check=True).stdout


class FrameRateTests(CheckerCase):
    """Measure the spacing of decoded pictures, not the advertised rate."""

    @classmethod
    def timed(cls, name, rate, selection):
        path = cls.tmp / name
        # Older FFmpeg versions may duplicate the selected frames to make MP4 constant-rate.
        # Keep their original timing; FFmpeg 9 no longer accepts the old -vsync option.
        options = subprocess.run(["ffmpeg", "-hide_banner", "-h", "full"],
                                 capture_output=True, text=True, check=True).stdout
        sync_option = "-fps_mode" if re.search(r"(?m)^-fps_mode\b", options) else "-vsync"
        # MKV stores millisecond ticks, so even regular 29.97 fps needs rounding.
        ffmpeg("-f", "lavfi", "-i", f"testsrc2=size=180x320:rate={rate}:duration=6",
               "-vf", f"select='{selection}'", sync_option, "vfr",
               "-c:v", "mpeg4", "-q:v", 5, path)
        return path

    def timing_check(self, video, *flags):
        run = self.check(video, "--json", "--check-vfr", "--allow-silent", *flags)
        self.assertIn(run.returncode, (0, 1), run.stdout + run.stderr)
        report = json.loads(run.stdout)
        self.assertTrue(report["changed_settings"]["check_vfr"])
        return next(c for c in report["checks"] if c["id"] == "frame_rate")

    def test_regular_and_fractional_rates_pass(self):
        for name, rate in (("integer.mp4", "25"), ("fractional.mkv", "30000/1001")):
            with self.subTest(rate=rate):
                result = self.timing_check(self.timed(name, rate, "1"))
                self.assertEqual(result["status"], "PASS")
                self.assertGreater(result["data"]["frames"], 100)

    def test_remuxed_sixty_fps_is_not_variable(self):
        source = self.timed("sixty.mkv", "60", "1")
        clip = self.tmp / "sixty-remux.mp4"
        ffmpeg("-i", source, "-c", "copy", clip)
        result = self.timing_check(clip)
        self.assertEqual(result["status"], "PASS")
        self.assertGreater(result["data"]["frames"], 300)

    def test_deliberately_uneven_frames_warn(self):
        clip = self.timed("uneven.mp4", "25", "not(mod(n,3))*between(t,2,4)+not(between(t,2,4))")
        result = self.timing_check(clip)
        self.assertEqual(result["status"], "WARN")
        self.assertTrue(result["data"]["variable"])
        self.assertIn("constant frame rate", result["fix"])

    def test_timing_beyond_the_length_limit_is_not_scanned(self):
        clip = self.timed("late-vfr.mp4", "25", "lt(t,4)+gte(t,4)*not(mod(n,3))")
        result = self.timing_check(clip, "--max-duration", "3")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["data"]["scanned_seconds"], 3)
        self.assertLessEqual(result["data"]["frames"], 75)
        self.assertEqual(self.timing_check(clip)["status"], "WARN")

    def test_opt_in_text_and_default_reports(self):
        report = json.loads(self.check(self.good, "--json").stdout)
        self.assertNotIn("frame_rate", [c["id"] for c in report["checks"]])
        self.assertNotIn("check_vfr", report["changed_settings"])
        self.assertNotIn("Frame rate:", self.check(self.good).stdout)
        self.assert_output(self.check(self.good, "--check-vfr"), 0,
                           "[PASS] Frame rate:", "check-vfr = on")

    def test_tick_rounding_and_unmeasurable_timing(self):
        for ticks, status in (
            ([0, 33, 67, 100, 133, 167], "PASS"),
            ([10**12, 10**12 + 10, 10**12 + 20], "PASS"),
            ([0, 40, 80, 160], "WARN"),
            ([0, 33, 66, 99, 132, 166, 200, 234, 268], "WARN"),
            ([0, 0, 1], "WARN"),
            ([0, None, 1], "WARN"),
            ([0, 1], "WARN"),
        ):
            with self.subTest(ticks=ticks):
                self.assertEqual(check_short.frame_rate_result(ticks, 6)[0], status)
        # Finer MP4 ticks retain the original millisecond rounding after remux.
        self.assertEqual(check_short.frame_rate_result([0, 272, 528, 800, 1072], 6, "1/16000")[0], "PASS")
        # A dropped picture or accumulated drift is still genuinely uneven.
        self.assertEqual(check_short.frame_rate_result([0, 272, 800, 1072], 6, "1/16000")[0], "WARN")
        self.assertEqual(check_short.frame_rate_result([0, 528, 1056, 1584, 2112, 2656, 3200, 3744, 4288], 6, "1/16000")[0], "WARN")


class RotationTests(CheckerCase):
    """Phones often store a sideways picture plus a note that says how to turn it."""

    LEFT, RIGHT = "w=240:h=ih", "x=iw-240:w=240:h=ih"
    TOP, BOTTOM = "h=240:w=iw", "y=ih-240:w=iw:h=240"

    def banded(self, name, size, red, blue):
        """Make a clip with a red band that should end up on top, and a blue one at the bottom."""
        return self.make(name, size, video=f"{CUTS},drawbox={red}:color=red:t=fill,drawbox={blue}:color=blue:t=fill")

    def turned(self, stored, turn, name):
        """Copy a clip with a note to turn it by this much, anticlockwise."""
        path = self.tmp / name
        try:
            ffmpeg("-display_rotation", turn, "-i", stored, "-c", "copy", path)
            return path
        except subprocess.CalledProcessError:  # older than ffmpeg 6, which only knows the "rotate" way
            for value in (turn, -turn % 360):
                ffmpeg("-i", stored, "-c", "copy", "-metadata:s:v", f"rotate={value}", path)
                info = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                                      capture_output=True, text=True, check=True).stdout
                sides = [side for stream in json.loads(info)["streams"] for side in stream.get("side_data_list", [])]
                if [round(float(side["rotation"])) % 360 for side in sides if "rotation" in side] == [turn]:
                    return path
        self.fail(f"could not make a clip turned by {turn}")

    def tagged(self, stored, turn, name):
        """Copy a clip with only the old text tag. Some versions refuse to write it, so it is renamed afterwards."""
        path = self.tmp / name
        ffmpeg("-i", stored, "-c", "copy", "-write_crc32", "0", "-metadata:s:v", f"ROTATX={turn}", path)
        data = path.read_bytes()
        self.assertEqual(data.count(b"ROTATX"), 1)
        path.write_bytes(data.replace(b"ROTATX", b"ROTATE"))
        return path

    def assert_upright(self, size=(1080, 1920)):
        for frame in FRAMES:
            path = self.tmp / "frames" / frame
            # Shrinking to 3x9 dots leaves one dot for the middle of the top and one for the bottom.
            dots = ffmpeg("-i", path, "-vf", "scale=3:9:flags=area,format=rgb24", "-f", "rawvideo", "-")
            top, bottom = dots[3:6], dots[8 * 9 + 3:8 * 9 + 6]
            self.assertTrue(top[0] > 180 and max(top[1:]) < 80, (frame, list(top)))
            self.assertTrue(bottom[2] > 180 and max(bottom[:2]) < 80, (frame, list(bottom)))
            info = json.loads(subprocess.run(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                capture_output=True, text=True, check=True).stdout)["streams"][0]
            self.assertEqual((info["width"], info["height"]), size)
            # A leftover turning note would make some viewers turn the picture twice.
            self.assertEqual(check_short.rotation(info)[0], 0)

    def test_rotated_phone_videos_pass_with_upright_pictures(self):
        # ffmpeg counts these turns anticlockwise, so 90 moves the right edge to the top.
        for turn, size, red, blue in ((90, "1920x1080", self.RIGHT, self.LEFT), (270, "1920x1080", self.LEFT, self.RIGHT),
                                      (180, "1080x1920", self.BOTTOM, self.TOP)):
            with self.subTest(turn=turn):
                stored = self.banded(f"stored{turn}.mp4", size, red, blue)
                data = self.assert_checks(self.turned(stored, turn, f"turned{turn}.mp4"), "PASS")
                self.assertEqual(data["resolution"], {"width": 1080, "height": 1920})
                self.assert_upright()

    def test_old_text_only_rotate_tag(self):
        # These tags count clockwise, so 90 moves the left edge to the top.
        for turn, size, red, blue in ((90, "1920x1080", self.LEFT, self.RIGHT), (270, "1920x1080", self.RIGHT, self.LEFT),
                                      (180, "1080x1920", self.BOTTOM, self.TOP)):
            with self.subTest(turn=turn):
                stored = self.banded(f"plain{turn}.mp4", size, red, blue)
                self.assert_checks(self.tagged(stored, turn, f"tagged{turn}.mkv"), "PASS")
                self.assert_upright()

    def test_bars_are_measured_after_turning(self):
        # Bars at the sides of the stored picture are at the top and bottom for the viewer.
        stored = self.make("side_bars.mp4", "1920x1080", video=f"{CUTS},scale=608:1080,pad=1920:1080:-1:-1:black,setsar=1")
        data = self.assert_checks(self.tagged(stored, 90, "side_bars.mkv"), "FAIL", black_bars="FAIL")
        self.assertEqual(data["black_bars"]["side"], "top and bottom")

    def test_vertical_file_shown_sideways_fails(self):
        self.assert_checks(self.turned(self.good, 90, "lying.mp4"), "FAIL", resolution="FAIL", aspect_ratio="FAIL")

    def test_odd_rotation_values_do_not_crash(self):
        for value in ("sideways", "", None, "nan", "inf"):
            self.assertEqual(check_short.rotation({"tags": {"rotate": value}}), (0, ""))
        self.assertEqual(check_short.rotation({"side_data_list": [{"rotation": -90}], "tags": {"rotate": "90"}}),
                         (270, ""))


class FileNameTests(CheckerCase):
    ODD = "it's a \"final\" clip 100%d \U0001f3ac \u00e9 #1 & <b>?.mp4"

    def test_output_cleanup_never_deletes_the_input_video(self):
        folder = self.tmp / "collision"
        folder.mkdir()
        video = folder / check_short.HTML_NAME
        content = self.good.read_bytes()
        video.write_bytes(content)

        result = self.check(video, "--frames-dir", folder)

        self.assertTrue(video.is_file(), result.stderr)
        self.assertEqual(video.read_bytes(), content)
        self.assert_output(result, 2, "would replace the input video")

    def test_output_cleanup_ignores_capitals_like_the_disk_does(self):
        folder = self.tmp / "capitals"
        folder.mkdir()
        video = folder / check_short.HTML_NAME.upper()  # the same file as the report on most Macs and Windows PCs
        content = self.good.read_bytes()
        video.write_bytes(content)

        for flags in ((), ("--html",)):
            with self.subTest(flags=flags):
                result = self.check(video, "--frames-dir", folder, *flags)
                self.assertTrue(video.is_file(), result.stderr)
                self.assertEqual(video.read_bytes(), content)
                report = folder / check_short.HTML_NAME
                if report.exists() and report.samefile(video):
                    self.assert_output(result, 2, "would replace the input video")

    def test_missing_output_parent_cannot_hide_an_input_collision(self):
        folder = self.tmp / "missing-parent"
        folder.mkdir()
        for flags in (("--report-html", "a/b/../../shorts-qa-report.html"),
                      ("--frames-dir", "a/b/../..", "--html")):
            with self.subTest(flags=flags):
                video = folder / check_short.HTML_NAME
                shutil.copyfile(self.good, video)
                result = subprocess.run([sys.executable, str(check_short.__file__), video.name, *flags],
                                        cwd=folder, capture_output=True, text=True)
                self.assert_output(result, 2, "would replace the input video")
                self.assertEqual(list(folder.iterdir()), [video])
                self.assertEqual(video.read_bytes(), self.good.read_bytes())

    def test_diff_checks_both_inputs_before_clearing_either_folder(self):
        folder = self.tmp / "diff-collision"
        protected = folder / "new" / check_short.SHOTS_NAME
        protected.parent.mkdir(parents=True)
        shutil.copyfile(self.good, protected)
        previous = folder / "old" / check_short.SHEET_NAME
        previous.parent.mkdir()
        previous.write_bytes(b"earlier sheet")

        result = self.check("--diff", protected, self.good, "--frames-dir", folder)

        self.assert_output(result, 2, "would replace the input video")
        self.assertEqual(protected.read_bytes(), self.good.read_bytes())
        self.assertEqual(previous.read_bytes(), b"earlier sheet")

    def test_batch_checks_all_inputs_before_clearing_summary_or_frames(self):
        folder = self.tmp / "batch-collision"
        videos, frames = folder / "videos", folder / "frames"
        videos.mkdir(parents=True)
        protected = frames / "b.mp4" / check_short.HTML_NAME
        protected.parent.mkdir(parents=True)
        shutil.copyfile(self.good, protected)
        (videos / "a.mp4").symlink_to(protected)
        shutil.copyfile(self.good, videos / "b.mp4")
        summary = folder / "summary.html"
        summary.write_text("earlier summary", encoding="utf-8")

        result = self.check("--batch", videos, "--frames-dir", frames, "--report-html", summary)

        self.assert_output(result, 2, "would replace the input video")
        self.assertEqual(protected.read_bytes(), self.good.read_bytes())
        self.assertEqual(summary.read_text(encoding="utf-8"), "earlier summary")
        self.assertFalse((frames / "a.mp4").exists())

    def local(self, *arguments, env=None):
        """Run the checker from inside the test folder, so names are given without a path."""
        return subprocess.run([sys.executable, str(check_short.__file__), *arguments],
                              cwd=self.tmp, capture_output=True, text=True, env=env, encoding="utf-8")

    def test_spaces_quotes_and_emoji(self):
        shutil.copy(self.good, self.tmp / self.ODD)
        run = self.local(self.ODD, "--html")
        self.assert_output(run, 0, f"shorts-qa report: {self.ODD}", "RESULT: PASS")
        page = (self.tmp / "shorts-qa-frames" / "shorts-qa-report.html").read_text(encoding="utf-8")
        self.assertIn("&lt;b&gt;", page)
        self.assertNotIn("<b>", page)
        self.assertEqual(page.count("data:image/jpeg;base64,/9j/"), 5 + 4)  # the stills, and one for each shot

    def test_name_the_terminal_cannot_show(self):
        shutil.copy(self.good, self.tmp / self.ODD)
        run = self.local(self.ODD, env={**os.environ, "PYTHONIOENCODING": "ascii"})
        self.assert_output(run, 0, "\\U0001f3ac", "RESULT: PASS")

    def test_names_that_start_with_a_hyphen(self):
        shutil.copy(self.good, self.tmp / "-clip.mp4")
        self.assert_output(self.local("-clip.mp4", "--frames-dir", "one"), 0, "report: -clip.mp4", "RESULT: PASS")
        self.assert_output(self.local("--diff", "-clip.mp4", "good.mp4"), 0, "RESULT (new video): PASS")
        self.assert_output(self.local("-missing.mp4"), 2, "-missing.mp4")
        (self.tmp / "-folder").mkdir()
        shutil.copy(self.good, self.tmp / "-folder")
        self.assert_output(self.local("--batch", "-folder"), 0, "RESULT: PASS")

    def test_folder_report_links_work_for_odd_names(self):
        folder = self.tmp / "odd folder"
        folder.mkdir()
        for name in (self.ODD, "-clip 50%.mp4"):
            shutil.copy(self.good, folder / name)
        self.assert_output(self.local("--batch", "odd folder", "--frames-dir", "out", "--html"), 0, "2 videos")
        links = re.findall('href="([^"]+)"', (self.tmp / "out" / "shorts-qa-report.html").read_text(encoding="utf-8"))
        self.assertEqual(len(links), 2)
        for link in links:
            self.assertTrue((self.tmp / "out" / unquote(link)).is_file(), link)

    def test_custom_batch_report_links_to_video_pages(self):
        folder = self.tmp / "custom videos"
        folder.mkdir()
        shutil.copy(self.good, folder / self.ODD)
        self.assert_output(self.local("--batch", folder.name, "--frames-dir", "frames with spaces",
                                      "--report-html", "reports/custom.html"), 0, "1 video")

        page = self.tmp / "reports" / "custom.html"
        links = re.findall('href="([^"]+)"', page.read_text(encoding="utf-8"))
        self.assertEqual(len(links), 1)
        self.assertTrue((page.parent / unquote(links[0])).is_file(), links[0])

    def test_custom_batch_links_resolve_from_a_symlinked_report_folder(self):
        folder = self.tmp / "linked videos"
        folder.mkdir()
        shutil.copyfile(self.good, folder / "clip.mp4")
        real_folder = self.tmp / "nested" / "pages"
        real_folder.mkdir(parents=True)
        alias = self.tmp / "alias"
        alias.symlink_to(real_folder, target_is_directory=True)

        result = self.local("--batch", folder.name, "--frames-dir", "linked frames",
                            "--report-html", "alias/report.html")

        self.assert_output(result, 0)
        page = alias / "report.html"
        link, = re.findall('href="([^"]+)"', page.read_text(encoding="utf-8"))
        # The browser collapses ".." in the address before following the symlink.
        self.assertTrue(Path(os.path.normpath(page.parent / unquote(link))).is_file(), link)

    def test_awkward_pictures_folders(self):
        # ffmpeg can read these as a web address, numbered pictures or an option.
        for folder in ("day:1/out", "100%d done", "50%03d", "./-out"):
            with self.subTest(folder=folder):
                self.assert_output(self.local("good.mp4", "--frames-dir", folder, "--html"), 0, "RESULT: PASS")
                page = (self.tmp / folder / "shorts-qa-report.html").read_text(encoding="utf-8")
                self.assertEqual(page.count("data:image/jpeg;base64,/9j/"), 5 + 4)  # the stills, and one for each shot

    def test_empty_pictures_folder_name_means_the_current_folder(self):
        self.assert_output(self.local("good.mp4", "--frames-dir", "", "--html"), 0, "RESULT: PASS")

    def test_ffmpeg_found_through_a_relative_folder(self):
        tools = self.tmp / "tools"
        tools.mkdir()
        for name in ("ffmpeg", "ffprobe"):
            (tools / name).symlink_to(shutil.which(name))
        run = self.local("good.mp4", "--frames-dir", "elsewhere", env={**os.environ, "PATH": "tools"})
        self.assert_output(run, 0, "RESULT: PASS")

    def test_ffmpeg_never_sees_the_pictures_folder_name(self):
        # Versions of ffmpeg differ in which names they misread, so check what they are given.
        real, seen = check_short.run, []

        def spy(command, **options):
            seen.extend(command[1:])
            return real(command, **options)

        args = check_short.build_parser().parse_args(["x"])
        folder = self.tmp / "secret%d"
        with mock.patch.object(check_short, "run", spy):
            check_short.check(self.good, folder, args)
            self.assertEqual(len(check_short.small_stills("ffmpeg", folder, (1080, 1920))), 5)
        self.assertFalse([word for word in seen if "secret" in word])

    def test_name_that_is_not_valid_text(self):
        # Linux allows names like this. macOS does not, so no real file is made.
        name = os.fsdecode(b"bad\xff.mp4")
        row = {"rank": 1, "file": name, "result": "PASS", "issues": [], "error": None}
        report = {"counts": dict.fromkeys(("PASS", "WARN", "FAIL", "ERROR"), 0), "videos": [row],
                  "top_issues": [], "changed_settings": {}}
        page = self.tmp / "bad-name.html"
        check_short.save_page(page, html_report.batch_page(report, "r.html"))
        self.assertIn('href="bad%FF.mp4/r.html"', page.read_text(encoding="utf-8"))


class BadFileTests(CheckerCase):
    def assert_cannot_check(self, name, *words):
        self.assert_output(self.check(self.tmp / name), 2, "ERROR: ", "RESULT: COULD NOT CHECK", *words)
        run = self.check(self.tmp / name, "--json")
        self.assertEqual((run.returncode, json.loads(run.stdout)["result"]), (2, "ERROR"))

    def test_empty_and_corrupt_files(self):
        (self.tmp / "zero.mp4").touch()
        self.assert_cannot_check("zero.mp4", "'zero.mp4' is empty (0 bytes)", "Export or download it again")
        (self.tmp / "dummy.mp4").write_bytes(bytes(range(256)) * 80)
        self.assert_cannot_check("dummy.mp4", "could not read 'dummy.mp4'", "export it again")
        (self.tmp / "cut.mp4").write_bytes(self.good.read_bytes()[:60000])  # an export that never finished
        self.assert_cannot_check("cut.mp4", "could not read 'cut.mp4'", "cut off")

    def test_files_that_are_not_videos(self):
        ffmpeg("-i", self.good, "-vn", "-c", "copy", self.tmp / "sound.m4a")
        self.assert_cannot_check("sound.m4a", "no video in it")
        for name in ("photo.png", "photo.jpg"):
            ffmpeg("-i", self.good, "-frames:v", "1", "-update", "1", self.tmp / name)
            self.assert_cannot_check(name, f"'{name}' is a picture, not a video")

    def test_folder_or_impossible_name_instead_of_a_video(self):
        (self.tmp / "clips").mkdir()
        self.assert_cannot_check("clips", "'clips' is a folder", "Use --batch")
        self.assert_cannot_check("x" * 300, "no file found")

    def test_sound_track_with_nothing_in_it_counts_as_missing(self):
        empty = self.tmp / "empty.mkv"
        ffmpeg("-i", self.good, "-af", "atrim=start=99", "-c:v", "copy", empty)
        self.assert_checks(empty, "FAIL", audio_track="FAIL", loudness="SKIP", dead_air="SKIP")

    def test_downloads_that_stopped_early_fail(self):
        for kind, flags in (("mp4", ("-movflags", "+faststart")), ("mkv", ())):
            whole = self.tmp / f"whole.{kind}"
            ffmpeg("-i", self.good, "-c", "copy", *flags, whole)
            for share in (0.5, 0.9):
                with self.subTest(kind=kind, share=share):
                    part = self.tmp / f"part{share}.{kind}"
                    part.write_bytes(whole.read_bytes()[:int(whole.stat().st_size * share)])
                    self.assert_output(self.check(part), 1, "[FAIL] Duration: 8.", "its picture stops at",
                                       "The file looks cut off")

    def test_still_ending_in_a_healthy_file_is_not_called_cut_off(self):
        # Screen recordings can hold one last picture for a while instead of repeating it.
        short, held = self.tmp / "short.mp4", self.tmp / "held.mp4"
        ffmpeg("-i", self.good, "-vf", "trim=end=6", "-c:v", "mpeg4", "-q:v", "3", short)
        try:
            ffmpeg("-i", short, "-c", "copy", "-bsf:v", r"setts=duration=if(gte(PTS*TB\,5.85)\,2.1/TB\,DURATION)", held)
        except subprocess.CalledProcessError:
            self.skipTest("this ffmpeg is too old to make the sample video")
        report = json.loads(self.check(held, "--json").stdout)
        duration = next(c for c in report["checks"] if c["id"] == "duration")
        self.assertEqual(duration["status"], "PASS", duration)
        self.assertEqual(duration["data"]["scanned_seconds"], 8, "the picture itself must last 8 seconds")
        frames = next(c for c in report["checks"] if c["id"] == "key_frames")
        self.assertEqual(frames["status"], "PASS", frames)

    def test_quietly_cut_off_file_is_not_mistaken_for_a_held_ending(self):
        # Cut exactly between two pictures, so ffmpeg has no damage to report.
        whole, cut = self.tmp / "quiet.mp4", self.tmp / "quiet_cut.mp4"
        ffmpeg("-i", self.good, "-an", "-c", "copy", "-movflags", "+faststart", whole)
        places = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "packet=pos", "-of", "csv=p=0", str(whole)],
                                capture_output=True, text=True, check=True).stdout.split()
        cut.write_bytes(whole.read_bytes()[:int(places[44].strip(","))])  # 44 of 80 pictures are left
        for limit in ("180", "4"):  # the second one stops scanning before the missing part
            with self.subTest(limit=limit):
                self.assert_output(self.check(cut, "--allow-silent", "--max-duration", limit), 1,
                                   "[FAIL] Key frames: could not save", "shorts-qa-5-end.jpg")

    def test_a_few_lost_frames_are_noticed_but_a_trim_is_not(self):
        # Losing the last 0.3 seconds is too little for the other signs, and ffmpeg reports no damage.
        whole, cut, trimmed = (self.tmp / f"{name}.mp4" for name in ("all", "lost", "trimmed"))
        ffmpeg("-i", self.good, "-c", "copy", "-movflags", "+faststart", whole)
        places = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pos",
                                 "-of", "csv=p=0", str(whole)], capture_output=True, text=True, check=True).stdout.split()
        cut.write_bytes(whole.read_bytes()[:int(places[-3].strip(","))])
        self.assert_output(self.check(cut), 1, "[FAIL] Duration: 8.", "its picture stops at 7.", "The file looks cut off")
        # Trimming without re-encoding keeps hidden frames in the file. Nothing is missing, so it must stay quiet.
        ffmpeg("-ss", "1.55", "-i", self.good, "-c", "copy", trimmed)
        for video in (whole, trimmed):
            self.assertFalse(check_short.is_cut_short(video), video.name)

    def test_silence_after_a_cut_off_is_not_a_second_problem(self):
        # Only the missing end is silent in one file. The other one also has a real gap before it.
        for name, sound, gaps in (("ends", "anull", 0), ("gap", "volume=0:enable='between(t,2,4)'", 1)):
            with self.subTest(name):
                whole, cut = self.tmp / f"{name}-whole.mp4", self.tmp / f"{name}-cut.mp4"
                ffmpeg("-i", self.make(f"{name}.mp4", sound=sound), "-c", "copy", "-movflags", "+faststart", whole)
                data = whole.read_bytes()
                cut.write_bytes(data[:len(data) * 3 // 4])
                found = {c["id"]: c for c in json.loads(self.check(cut, "--json").stdout)["checks"]}
                self.assertEqual(found["duration"]["status"], "FAIL")
                self.assertEqual(len(found["dead_air"]["data"]["gaps"]), gaps, found["dead_air"])

    def test_damage_in_the_middle_warns(self):
        # The length is right and the file ends normally, so only the parts that can't be decoded give it away.
        whole, broken = self.tmp / "sound.mp4", self.tmp / "middle.mp4"
        ffmpeg("-i", self.good, "-c", "copy", "-movflags", "+faststart", whole)
        data = bytearray(whole.read_bytes())
        start = len(data) // 2
        data[start:start + len(data) // 10] = b"\xff" * (len(data) // 10)
        broken.write_bytes(data)
        found = {c["id"]: c for c in json.loads(self.check(broken, "--json").stdout)["checks"]}
        for name, words in (("glitches", "pictures are damaged"), ("audio_track", "part of the sound is damaged")):
            self.assertEqual(found[name]["status"], "WARN", found[name])
            self.assertIn(words, found[name]["detail"])
            self.assertIn("Export or download the file again", found[name]["fix"])

    def test_a_little_damage_in_the_middle_warns(self):
        whole, broken = self.tmp / "little.mp4", self.tmp / "little-broken.mp4"
        ffmpeg("-i", self.good, "-c", "copy", "-movflags", "+faststart", whole)
        data = bytearray(whole.read_bytes())
        for part in (0.4, 0.5, 0.6):  # three small holes, where ffmpeg can still show most of the picture
            at = int(len(data) * part)
            data[at:at + 400] = bytes(n * 37 % 251 for n in range(400))
        broken.write_bytes(data)
        checks = {c["id"]: c for c in json.loads(self.check(broken, "--json").stdout)["checks"]}
        damage = checks["glitches"]["data"]["broken_parts"] + checks["audio_track"]["data"]["broken_parts"]
        self.assertGreaterEqual(damage, 2, checks["glitches"])
        self.assertIn("WARN", (checks["glitches"]["status"], checks["audio_track"]["status"]))

    def test_held_single_picture_has_an_every_shot_sheet(self):
        video = self.tmp / "single-held-frame.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=1/4", "-frames:v", "1",
               "-c:v", "mpeg4", video)

        run = self.check(video, "--allow-silent", "--json")

        self.assert_output(run, 0)
        report = json.loads(run.stdout)
        key_frames = next(c for c in report["checks"] if c["id"] == "key_frames")
        self.assertTrue(key_frames["data"]["shot_times"])
        self.assertTrue((self.tmp / "frames" / check_short.SHOTS_NAME).is_file())

    def test_held_picture_never_replaces_an_earlier_one(self):
        real = check_short.run

        def broken_start(command, **options):
            return None if "0.000" in command else real(command, **options)

        with mock.patch.object(check_short, "run", broken_start):
            saved, failed = check_short.extract_frames(
                "ffmpeg", self.good, {"index": 0}, 8, self.tmp / "early", check_short.presets.load()["shorts"]["zones"], 6)
        self.assertEqual(failed, ["shorts-qa-1-start.jpg", check_short.SHEET_NAME])
        self.assertEqual(len(saved), 4)

    def test_another_run_clearing_the_folder_is_not_a_failure(self):
        # Two checks at once can share a pictures folder, and each one clears the old pictures first.
        real, folder = check_short.run, self.tmp / "shared"

        def cleared_midway(command, **options):
            result = real(command, **options)
            for picture in folder.glob("shorts-qa-*"):
                picture.unlink()
            return result

        with mock.patch.object(check_short, "run", cleared_midway):
            saved, failed = check_short.extract_frames(
                "ffmpeg", self.good, {"index": 0}, 8, folder, check_short.presets.load()["shorts"], None)
        self.assertEqual((len(saved), failed), (6, []))
        self.assertEqual(list(folder.glob(".*")), [], "the private folder must be removed")

    def test_hidden_footage_in_a_trimmed_video_does_not_count(self):
        # Editors can trim without re-exporting. The file then keeps earlier pictures that nobody sees.
        source = self.tmp / "one_key.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=10:duration=12", "-c:v", "mpeg4", "-q:v", "5",
               "-g", "600", "-sc_threshold", "1000000000", source)
        trimmed, cut = self.tmp / "trimmed.mp4", self.tmp / "trimmed_cut.mp4"
        ffmpeg("-ss", "4", "-i", source, "-c", "copy", "-movflags", "+faststart", trimmed)
        self.assertAlmostEqual(check_short.picture_length("ffprobe", trimmed, {"index": 0}), 8, delta=0.2)
        cut.write_bytes(trimmed.read_bytes()[:int(trimmed.stat().st_size * 0.7)])
        self.assert_output(self.check(cut, "--allow-silent"), 1, "shorts-qa-5-end.jpg", "RESULT: FAIL")

    def test_delayed_picture_ending_with_sound_does_not_report_an_audio_tail(self):
        video = self.tmp / "delayed-picture.mp4"
        report_path = self.tmp / "delayed-picture.html"
        ffmpeg("-itsoffset", "1.5", "-i", self.good, "-f", "lavfi", "-i", "sine=duration=9.5",
               "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", video)

        run = self.check(video, "--json", "--report-html", report_path)

        self.assert_output(run, 0)
        duration = next(c for c in json.loads(run.stdout)["checks"] if c["id"] == "duration")
        self.assertEqual(duration["status"], "PASS", duration)
        self.assertNotIn("striped part has no picture", report_path.read_text(encoding="utf-8"))

    def test_duration_and_tail_use_the_containers_existing_length_source(self):
        picture = self.tmp / "tail-picture.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=10:duration=2",
               "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast", picture)
        for extension in ("mp4", "mkv", "webm", "flv"):
            codecs = ("-c:v", "libvpx-vp9", "-deadline", "realtime", "-threads", "1", "-c:a", "libopus") \
                if extension == "webm" else ("-c:v", "copy", "-c:a", "aac")
            for seconds in (3.5, 5.9):
                with self.subTest(extension=extension, sound_seconds=seconds):
                    video = self.tmp / f"offset-{seconds}.{extension}"
                    ffmpeg("-itsoffset", "1.5", "-i", picture, "-f", "lavfi", "-i", f"sine=duration={seconds}",
                           "-map", "0:v", "-map", "1:a", *codecs, video)
                    run = self.check(video, "--json")
                    checks = {c["id"]: c for c in json.loads(run.stdout)["checks"]}
                    duration = checks["duration"]
                    expected_scan = {"mp4": 2, "mkv": 3.5, "webm": 3.5, "flv": seconds}[extension]
                    self.assertAlmostEqual(duration["data"]["scanned_seconds"], expected_scan, delta=0.1)
                    if extension != "mp4":
                        self.assertNotIn("picture_start", duration["data"])
                    # FFmpeg 8.0 can report an error for a late-start WebM.
                    if extension != "webm":
                        self.assertIn(run.returncode, (0, 1), run.stdout + run.stderr)
                        expected = "WARN" if seconds == 5.9 and extension != "flv" else "PASS"
                        self.assertEqual(duration["status"], expected, duration)

    def test_late_transport_stream_keeps_the_original_still_seek_offsets(self):
        picture = self.tmp / "transport-picture.mp4"
        video = self.tmp / "late-picture.ts"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=3",
               "-c:v", "libx264", "-threads", "1", "-g", "30", picture)
        ffmpeg("-itsoffset", "1.5", "-i", picture, "-f", "lavfi", "-i", "sine=duration=4.5",
               "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", video)
        args = check_short.build_parser().parse_args([str(video), "--bar-check", "off"])

        # Seeking within a TS depends on the FFmpeg version. Check the offsets before seeking.
        with mock.patch.object(check_short, "extract_frames", return_value=([], [])) as extract:
            with mock.patch.object(check_short, "save_shots", return_value=[]) as shots:
                report, _ = check_short.check(video, self.tmp / "frames", args)

        duration = next(c for c in report["checks"] if c["id"] == "duration")
        self.assertAlmostEqual(duration["data"]["scanned_seconds"], 3, delta=0.1)
        self.assertNotIn("picture_start", duration["data"])
        self.assertEqual(extract.call_args.kwargs["late"], 0)
        self.assertAlmostEqual(shots.call_args.args[4], 1.5, delta=0.1)

    def test_zero_filled_mkv_and_cut_flv_are_still_damaged(self):
        source = self.tmp / "download-source.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=5",
               "-f", "lavfi", "-i", "sine=duration=5", "-c:v", "libx264", "-preset", "ultrafast",
               "-threads", "1", "-g", "30", "-c:a", "aac", source)
        for extension, share in (("mkv", 0.6), ("flv", 0.4)):
            with self.subTest(extension=extension):
                whole = self.tmp / f"download.{extension}"
                ffmpeg("-i", source, "-c", "copy", whole)
                data = whole.read_bytes()
                cut = int(len(data) * share)
                damaged = self.tmp / f"damaged-download.{extension}"
                damaged.write_bytes(data[:cut] + (bytes(len(data) - cut) if extension == "mkv" else b""))

                run = self.check(damaged, "--json")

                self.assert_output(run, 1)
                duration = next(c for c in json.loads(run.stdout)["checks"] if c["id"] == "duration")
                self.assertEqual(duration["status"], "FAIL", duration)
                self.assertIn("file is damaged", duration["detail"])
                self.assertAlmostEqual(duration["data"]["picture_stops"], 5 * share, delta=1 / 30 + 0.01)

    def test_late_mkv_still_warns_about_a_silent_ending(self):
        video = self.tmp / "late-silent-end.mkv"
        ffmpeg("-itsoffset", "1.5", "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=3.5",
               "-f", "lavfi", "-i", "sine=duration=5", "-af", "volume=enable='gte(t,3.8)':volume=0",
               "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast",
               "-threads", "1", "-c:a", "aac", video)

        run = self.check(video, "--json")

        self.assert_output(run, 0)
        report = json.loads(run.stdout)
        dead_air = next(c for c in report["checks"] if c["id"] == "dead_air")
        self.assertEqual(dead_air["status"], "WARN", dead_air)
        (start, end), = dead_air["data"]["gaps"]
        self.assertAlmostEqual(start, 3.8, delta=1 / 30)
        self.assertAlmostEqual(end, 5.0, delta=1 / 30)

    def test_late_start_does_not_count_as_picture_time(self):
        late, cut = self.tmp / "late.mp4", self.tmp / "late_cut.mp4"
        ffmpeg("-i", self.good, "-an", "-c", "copy", "-output_ts_offset", "4", "-movflags", "+faststart", late)
        self.assertAlmostEqual(check_short.picture_length("ffprobe", late, {"index": 0}), 8, delta=0.2)
        cut.write_bytes(late.read_bytes()[:int(late.stat().st_size * 0.7)])
        self.assert_output(self.check(cut, "--allow-silent"), 1, "shorts-qa-5-end.jpg", "RESULT: FAIL")

    def test_normal_and_half_scanned_videos_are_never_called_held(self):
        # When the scan stops at a limit, the last picture it saw is not the last one in the file.
        for limit in ("180", "4"):
            args = check_short.build_parser().parse_args(["x", "--max-duration", limit])
            with mock.patch.object(check_short, "extract_frames", return_value=([], [])) as extract:
                check_short.check(self.good, self.tmp, args)
            self.assertIsNone(extract.call_args.args[-1], limit)

    def test_cut_off_needs_damage_and_a_missing_end(self):
        def stops(pictures_a_second, last, message):
            times = [n / pictures_a_second for n in range(int(last * pictures_a_second) + 1)]
            text = "".join(f"frame:0 pts:0 pts_time:{at}\nlavfi.scene_score=0.0\n" for at in times)
            result = subprocess.CompletedProcess([], 0, stdout=text, stderr=message)
            with mock.patch.object(check_short, "run", return_value=result):
                return check_short.scan_picture("ffmpeg", "clip.mp4", {"index": 0}, 8, 4)[3]

        self.assertEqual(stops(10, 7, "[h264 @ 0x1] [error] some damage"), 7)
        self.assertIsNone(stops(10, 7, ""), "no damage was reported")
        self.assertIsNone(stops(10, 7, "[swscaler @ 0x1] [warning] deprecated format"), "a warning is not damage")
        self.assertIsNone(stops(10, 7.9, "[h264 @ 0x1] [error] some damage"), "nothing is missing")
        self.assertIsNone(stops(1, 7, "[h264 @ 0x1] [error] some damage"), "at 1 picture a second, the last one starts at 7s")

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "an administrator can open every folder")
    def test_folder_that_cannot_be_opened(self):
        locked = self.tmp / "locked"
        locked.mkdir()
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        self.assert_output(self.check("--batch", locked), 2, "the folder 'locked' cannot be opened")

    def test_bad_files_do_not_stop_a_folder_check(self):
        folder = self.tmp / "mixed"
        folder.mkdir()
        shutil.copy(self.good, folder)
        (folder / "zero.mp4").touch()
        self.assert_output(self.check("--batch", folder), 2, "is empty (0 bytes)", "1 PASS", "1 ERROR")


if __name__ == "__main__":
    unittest.main()
