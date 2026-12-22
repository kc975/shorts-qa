"""Tests for the platform presets and the HTML report."""
import json
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import ROOT, CheckerCase  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
from check_short import SAFE_ZONES, ZONE_COLORS  # noqa: E402


class PlatformTests(CheckerCase):
    def test_zones_stay_inside_the_picture(self):
        for zones in SAFE_ZONES.values():
            self.assertEqual(set(zones), set(ZONE_COLORS))
            for x, y, w, h in zones.values():
                self.assertTrue(x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 1.0001 and y + h <= 1.0001)

    def test_each_platform_draws_its_own_sheet_but_judges_the_same(self):
        sheets, results = set(), set()
        for platform in SAFE_ZONES:
            report = json.loads(self.check(self.good, "--json", "--platform", platform).stdout)
            self.assertEqual(report["platform"], platform)
            results.add(report["result"])
            sheets.add((self.tmp / "frames" / "shorts-qa-contact-sheet.png").read_bytes())
        self.assertEqual((len(sheets), results), (3, {"PASS"}))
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

    def test_custom_place_and_part_that_was_not_scanned(self):
        target = self.tmp / "new" / "report.html"
        self.assert_output(self.check(self.good, "--report-html", str(target), "--max-duration", "5"), 1,
                           "HTML report saved: report.html")
        self.assertIn('class="unscanned" style="left:62.50%', self.read(target))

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
