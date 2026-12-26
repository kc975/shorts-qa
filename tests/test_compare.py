"""Tests for checking a folder and for comparing two versions of a video."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import CUTS, ROOT, CheckerCase  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import compare  # noqa: E402

LETTERBOX = f"{CUTS},scale=1080:608,pad=1080:1920:-1:-1:black,setsar=1"
GAP = "volume=enable='between(t,3,5)':volume=0"


class BatchTests(CheckerCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.folder = cls.tmp / "videos"
        cls.folder.mkdir()
        cls.good.rename(cls.folder / "a good one.mp4")
        cls.make("videos/bars.mp4", video=LETTERBOX, sound=GAP)
        cls.make("videos/gap.mov", sound=GAP)
        (cls.folder / "broken.mp4").write_text("not a video")
        (cls.folder / "._hidden.mp4").write_text("ignore me")
        (cls.folder / "notes.txt").write_text("ignore me")

    def test_mixed_folder_is_ranked_and_counted(self):
        run = self.check("--batch", str(self.folder), "--json", "--html")
        self.assertEqual(run.returncode, 1, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual([(v["file"], v["result"]) for v in report["videos"]],
                         [("bars.mp4", "FAIL"), ("broken.mp4", "ERROR"), ("gap.mov", "WARN"),
                          ("a good one.mp4", "PASS")])
        self.assertEqual(report["counts"], {"FAIL": 1, "ERROR": 1, "WARN": 1, "PASS": 1})
        self.assertEqual(report["top_issues"][0], {"id": "dead_air", "name": "Dead air", "FAIL": 0, "WARN": 2})
        self.assertNotIn(str(ROOT), run.stdout + run.stderr)
        # Each video keeps its own pictures and page, and the summary links to them.
        frames = self.tmp / "frames"
        self.assertEqual(len(list(frames.glob("*/shorts-qa-contact-sheet.png"))), 3)
        page = (frames / "shorts-qa-report.html").read_text(encoding="utf-8")
        self.assertIn('href="a%20good%20one.mp4/shorts-qa-report.html"', page)
        self.assertTrue((frames / "a good one.mp4" / "shorts-qa-report.html").is_file())
        self.assertNotIn(str(ROOT), page)

    def test_table_for_people(self):
        self.assert_output(self.check("--batch", str(self.folder)), 1, "4 videos, most work first",
                           "Totals: 1 PASS, 1 WARN, 1 ERROR, 1 FAIL", "Dead air: 2 WARN", "RESULT: FAIL")

    def test_empty_and_missing_folders_give_clear_errors(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        self.assert_output(self.check("--batch", str(empty)), 2, "no videos found")
        self.assert_output(self.check("--batch", str(self.tmp / "nope")), 2, "no folder found named 'nope'")


class DiffTests(CheckerCase):
    def names(self, report, group):
        return {item["id"] for item in report[group]}

    def test_fixed_render_shows_what_was_resolved(self):
        old = self.make("v1.mp4", video=LETTERBOX, sound=GAP)
        run = self.check("--diff", str(old), str(self.good), "--json")
        self.assert_output(run, 0)
        report = json.loads(run.stdout)
        self.assertEqual(self.names(report, "fixed"), {"black_bars", "dead_air"})
        for group in ("remains", "regressions", "not_comparable"):
            self.assertEqual(report[group], [])
        change = {item["name"]: item["change"] for item in report["measurements"]}
        self.assertEqual((change["Silent gaps"], change["Cuts"], change["Duration (s)"]), (-1, 0, 0))
        self.assertAlmostEqual(change["Dark edges (% of picture)"], -68, delta=2)
        self.assertTrue((self.tmp / "frames" / "old").is_dir() and (self.tmp / "frames" / "new").is_dir())

    def test_worse_render_shows_regressions_and_fails(self):
        worse = self.make("v2.mp4", video=LETTERBOX)
        self.assert_output(self.check("--diff", str(self.good), str(worse)), 1, "Fixed: none",
                           "New or worse: 1", "Black bars: PASS -> FAIL", "RESULT (new video): FAIL")

    def test_broken_video_is_named(self):
        broken = self.tmp / "broken.mp4"
        broken.write_text("not a video")
        self.assert_output(self.check("--diff", str(self.good), str(broken)), 2, "new video: ", "broken.mp4")

    def test_every_status_change_lands_in_the_right_group(self):
        def report(status):
            data = {"dead_air": {}, "frozen_picture": {"stretches": []}, "black_bars": {}, "loudness": {},
                    "duration": {"seconds": 1}, "cut_pacing": {"cuts": [], "average_shot_seconds": 1}}
            return {"file": "x", "result": status, "checks": [
                {"id": key, "name": key, "status": status, "detail": "", "fix": None, "data": value}
                for key, value in data.items()]}

        expected = {("FAIL", "PASS"): "fixed", ("WARN", "PASS"): "fixed", ("FAIL", "WARN"): "remains",
                    ("WARN", "WARN"): "remains", ("FAIL", "FAIL"): "remains", ("WARN", "FAIL"): "regressions",
                    ("PASS", "WARN"): "regressions", ("FAIL", "SKIP"): "not_comparable",
                    ("SKIP", "PASS"): "not_comparable", ("PASS", "PASS"): None, ("SKIP", "SKIP"): None,
                    ("PASS", "NOTE"): None, ("NOTE", "PASS"): None, ("WARN", "NOTE"): "fixed"}
        for (old, new), group in expected.items():
            result = compare.diff(report(old), report(new))
            used = [g for g in ("fixed", "remains", "regressions", "not_comparable") if result[g]]
            self.assertEqual(used, [group] if group else [], (old, new))


    def test_a_second_frozen_part_counts_as_worse(self):
        def report(*stretches):
            data = {"dead_air": {}, "frozen_picture": {"stretches": list(stretches)}, "black_bars": {}, "loudness": {},
                    "duration": {"seconds": 30}, "cut_pacing": {"cuts": [], "average_shot_seconds": 1}}
            return {"file": "x", "result": "WARN", "checks": [
                {"id": key, "name": key, "detail": "", "fix": None, "data": value,
                 "status": "WARN" if key == "frozen_picture" else "PASS"} for key, value in data.items()]}
        self.assertEqual(len(compare.diff(report([1, 6]), report([1, 6], [10, 16]))["regressions"]), 1)
        self.assertEqual(len(compare.diff(report([1, 6]), report([3, 8]))["remains"]), 1)

    def test_unreadable_old_video_still_reports_on_the_new_one(self):
        broken = self.tmp / "old_broken.mp4"
        broken.write_text("not a video")
        self.assert_output(self.check("--diff", str(broken), str(self.good)), 0, "old video could not be checked",
                           "Could not compare: none", "RESULT (new video): PASS")
        silent = self.make("no_sound.mp4", sound=None)
        run = self.check("--diff", str(broken), str(silent), "--json")
        self.assert_output(run, 1)
        self.assertEqual([i["id"] for i in json.loads(run.stdout)["not_comparable"]][:1], ["audio_track"])


class ModeTests(CheckerCase):
    def test_modes_cannot_be_mixed_or_left_out(self):
        good = str(self.good)
        for flags in ((good, "--batch", "."), ("--batch", ".", "--diff", good, good), ("--json",)):
            self.assert_output(self.check(*flags), 2, "give one video", "For example: ")
        self.assert_output(self.check("--diff", good, good, "--html"), 2, "not with --diff")


if __name__ == "__main__":
    unittest.main()
