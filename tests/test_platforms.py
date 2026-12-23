"""Tests for the app presets in platforms/. They need no video tools, so they finish in about a second."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import ROOT, TMP_PARENT  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
import presets  # noqa: E402

# One entry per file in platforms/, with the boxes as (x, y, width, height).
# Typing the numbers a second time catches slips, and shows reviewers every change.
EXPECTED = {
    "reels": {"buttons": (0.86, 0.48, 0.14, 0.32), "caption": (0, 0.78, 1, 0.22), "top": (0, 0, 1, 0.10)},
    "shorts": {"buttons": (0.84, 0.40, 0.16, 0.40), "caption": (0, 0.80, 1, 0.20), "top": (0, 0, 1, 0.07)},
    "tiktok": {"buttons": (0.86, 0.38, 0.14, 0.40), "caption": (0, 0.76, 1, 0.24), "top": (0, 0, 1, 0.08)},
}


class PresetTests(unittest.TestCase):
    def setUp(self):
        TMP_PARENT.mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(dir=TMP_PARENT))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_every_file_is_valid_and_matches_the_list_above(self):
        found = {name: preset["zones"] for name, preset in presets.load().items()}
        self.assertEqual(sorted(found), sorted(EXPECTED), "add an entry to EXPECTED for each file in platforms/")
        for name, zones in EXPECTED.items():
            with self.subTest(platform=name):
                self.assertEqual(found[name], zones)

    def test_the_guide_example_works(self):
        guide = (ROOT / "platforms" / "README.md").read_text(encoding="utf-8")
        (self.tmp / "example.json").write_text(re.search(r"```json\n(.*?)```", guide, re.S).group(1))
        self.assertEqual(list(presets.load(self.tmp)), ["example"])

    def test_hidden_files_and_windows_text_files_are_fine(self):
        text = (ROOT / "platforms" / "shorts.json").read_text(encoding="utf-8")
        (self.tmp / "app.json").write_text(text, encoding="utf-8-sig")  # Windows Notepad can add this marker
        (self.tmp / "._app.json").write_bytes(b"\x00\x05")
        self.assertEqual(list(presets.load(self.tmp)), ["app"])

    def test_a_new_file_works_without_changing_any_code(self):
        for part in ("scripts", "platforms"):
            shutil.copytree(ROOT / part, self.tmp / part, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(self.tmp / "platforms" / "shorts.json", self.tmp / "platforms" / "new-app.json")
        run = subprocess.run([sys.executable, str(self.tmp / "scripts" / "check_short.py"), "--help"],
                             capture_output=True, text=True)
        self.assertIn("new-app", run.stdout, run.stderr)

    def test_mistakes_get_a_clear_message(self):
        good = json.loads((ROOT / "platforms" / "shorts.json").read_text(encoding="utf-8"))

        def with_box(**changes):
            box = {**good["zones"]["buttons"], **changes}
            return json.dumps({**good, "zones": {"buttons": {k: v for k, v in box.items() if v is not None}}})

        for name, text, message in (
                ("My App.json", json.dumps(good), "file name may only use lowercase"),
                ("app.JSON", json.dumps(good), "file name may only use lowercase"),
                ("app.json", '{"name": "App",}', "not valid JSON"),
                ("app.json", "[" * 100000, "not valid JSON"),
                ("app.json", '{"zones": {"top": {}, "top": {}}}', "'top' appears twice"),
                ("app.json", "[]", "needs exactly these fields: name, source, zones"),
                ("app.json", json.dumps({**good, "extra": 1}), "needs exactly these fields"),
                ("app.json", json.dumps({**good, "source": " "}), "'source' must be text"),
                ("app.json", json.dumps({**good, "zones": {}}), "at least one zone"),
                ("app.json", json.dumps({**good, "zones": {"left": {}}}), "unknown zone 'left'"),
                ("app.json", with_box(width=None), "needs exactly x, y, width, height"),
                ("app.json", with_box(x=84), "'x' in zone 'buttons' must be a number from 0 to 1"),
                ("app.json", with_box(y="0.4"), "must be a number from 0 to 1"),
                ("app.json", with_box(y=True), "must be a number from 0 to 1"),
                ("app.json", with_box(y=float("nan")), "must be a number from 0 to 1"),
                ("app.json", with_box(height=0.001), "is too thin"),
                ("app.json", with_box(x=0.9), "goes past the edge"),
                ("app.json", with_box(y=0.9), "goes past the edge")):
            with self.subTest(message=message, text=text[:60]):
                folder = Path(tempfile.mkdtemp(dir=self.tmp))
                (folder / name).write_text(text)
                with self.assertRaises(presets.BadPreset) as caught:
                    presets.load(folder)
                self.assertIn(f"platforms/{name}: ", str(caught.exception))
                self.assertIn(message, str(caught.exception))

    def test_checker_explains_a_broken_or_missing_folder(self):
        shutil.copytree(ROOT / "scripts", self.tmp / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        script = self.tmp / "scripts" / "check_short.py"
        for message in ("missing or empty", "platforms/broken.json: this is not valid JSON"):
            run = subprocess.run([sys.executable, str(script), "x.mp4"], capture_output=True, text=True)
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertIn(message, run.stderr)
            self.assertNotIn("Traceback", run.stderr)
            (self.tmp / "platforms").mkdir(exist_ok=True)
            (self.tmp / "platforms" / "broken.json").write_text("{")


if __name__ == "__main__":
    unittest.main()
