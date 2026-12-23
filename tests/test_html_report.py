"""Tests for the safe-zone sheet and the HTML report. The preset files have their own tests in test_platforms.py."""
import json
import re
import subprocess
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import ROOT, SCRIPT, CheckerCase  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import html_report  # noqa: E402
import presets  # noqa: E402


class PlatformTests(CheckerCase):
    def test_each_platform_draws_its_own_sheet_but_judges_the_same(self):
        sheets = {}
        for platform in presets.load():
            report = json.loads(self.check(self.good, "--json", "--platform", platform).stdout)
            self.assertEqual(report["platform"], platform)
            self.assertEqual(report["result"], "PASS")
            sheets[platform] = (self.tmp / "frames" / "shorts-qa-contact-sheet.png").read_bytes()
        # Only these three have to look different. Other apps may have nearly the same boxes.
        self.assertEqual(len({sheets[name] for name in ("shorts", "reels", "tiktok")}), 3)
        self.assertEqual(json.loads(self.check(self.good, "--json").stdout)["platform"], "shorts")

    def test_unknown_platform_is_refused(self):
        self.assert_output(self.check(self.good, "--platform", "other"), 2, "invalid choice")


class HtmlTests(CheckerCase):
    def read(self, path):
        text = path.read_text(encoding="utf-8")
        HTMLParser().feed(text)
        self.assertNotIn(str(ROOT), text)
        # Nothing may load from outside the file.
        self.assertEqual(re.findall(r"https?://|<script|<link|@import|url\(", text), [])
        self.assertTrue(all(s.startswith("data:image/jpeg;base64,") for s in re.findall(r'src="([^"]*)"', text)))
        return text

    def test_page_matches_the_json_report(self):
        video = self.make("a&b <i>.mp4", video="loop=loop=-1:size=1,trim=end=8",
                          sound="volume=enable='between(t,3,5)':volume=0")
        run = self.check(video, "--json", "--html")
        self.assert_output(run, 0)
        report, text = json.loads(run.stdout), self.read(self.tmp / "frames" / "shorts-qa-report.html")
        self.assertIn("a&amp;b &lt;i&gt;.mp4", text)
        self.assertNotIn("<i>", text)
        self.assertEqual(text.count("data:image/jpeg"), 5)
        self.assertEqual({c["id"] for c in report["checks"] if c["fix"]},
                         {"dead_air", "cut_pacing", "frozen_picture"})
        for item in report["checks"]:
            self.assertIn(item["detail"], text)
            self.assertIn(item["fix"] or "", text)
        self.assertRegex(text, r'class="silent" style="left:37\.\d+%;width:2[45]\.\d+%"')
        self.assertIn('class="frozen" style="left:0.00%', text)

    def test_page_shows_the_chosen_app_and_escapes_its_name(self):
        self.assert_output(self.check(self.good, "--html", "--platform", "tiktok"), 0)
        text = self.read(self.tmp / "frames" / "shorts-qa-report.html")
        self.assertIn("Show areas that TikTok may cover", text)
        self.assertIn("top:76.00%", text)
        report = json.loads(self.check(self.good, "--json").stdout)
        app = {**presets.load()["shorts"], "name": "<b>App</b>"}
        page = html_report.video_page(report, [("start", b"")], app, presets.ZONE_COLORS)
        self.assertNotIn("<b>", page)
        self.assertEqual(page.count("&lt;b&gt;App&lt;/b&gt;"), 2)

    def test_custom_place_and_part_that_was_not_scanned(self):
        target = self.tmp / "new" / "report.html"
        self.assert_output(self.check(self.good, "--report-html", str(target), "--max-duration", "5"), 1,
                           "HTML report saved: report.html")
        text = self.read(target)
        self.assertIn('class="unscanned" style="left:62.50%', text)
        self.assertIn("past the length limit", text)

    def test_printed_path_opens_from_where_you_ran_it_but_never_shows_private_folders(self):
        run = subprocess.run([sys.executable, str(SCRIPT), self.good.name, "--html"], cwd=self.tmp,
                             capture_output=True, text=True)
        self.assert_output(run, 0)
        printed = run.stdout.split("HTML report saved: ")[1].strip()
        self.assertEqual(Path(printed), Path("shorts-qa-frames/shorts-qa-report.html"))
        self.assertTrue((self.tmp / printed).is_file())

    def test_sound_longer_than_the_picture_is_not_blamed_on_the_limit(self):
        report = json.loads(self.check(self.good, "--json").stdout)
        length = next(c for c in report["checks"] if c["id"] == "duration")["data"]
        for picture, sound, note in ((51.5, 51.6, False), (8, 10, True)):  # the first pair is 0.1000001 apart
            length.update(scanned_seconds=picture, seconds=sound)
            text = html_report.timeline(report)
            self.assertNotIn("length limit", text)
            self.assertEqual("has no picture" in text, note)
            self.assertEqual('class="unscanned"' in text, note)

    def test_missing_audio_page_still_works(self):
        silent = self.make("silent.mp4", sound=None)
        self.assert_output(self.check(silent, "--html"), 1)
        self.assertIn("not measured", self.read(self.tmp / "frames" / "shorts-qa-report.html"))

    def test_report_can_never_replace_the_video(self):
        before = self.good.read_bytes()
        self.assert_output(self.check(self.good, "--report-html", str(self.good)), 2, "ends in .html")
        self.assertEqual(self.good.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
