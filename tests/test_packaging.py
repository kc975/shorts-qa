"""Tests for pyproject.toml. They copy files the way an install would, so they need no internet."""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import ROOT, TMP_PARENT  # noqa: E402

PROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")


class PackagingTests(unittest.TestCase):
    def test_installed_layout_starts_and_finds_the_presets(self):
        TMP_PARENT.mkdir(exist_ok=True)
        tmp = Path(tempfile.mkdtemp(dir=TMP_PARENT))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        table = PROJECT.split("[tool.hatch.build.targets.wheel.force-include]")[1].split("\n[")[0]
        for source, target in re.findall(r'^"(.+)" = "(.+)"$', table, re.M):
            (tmp / target).parent.mkdir(exist_ok=True)
            copy = shutil.copytree if (ROOT / source).is_dir() else shutil.copy
            copy(ROOT / source, tmp / target)
        module, function = re.search(r'^shorts-qa = "(.+):(.+)"$', PROJECT, re.M).groups()
        run = subprocess.run([sys.executable, "-c", f"import sys; from {module} import {function}; sys.exit({function}())",
                              "--help"], cwd=tmp, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        for preset in (ROOT / "platforms").glob("*.json"):
            self.assertIn(preset.stem, run.stdout)

    def test_version_matches_the_skill(self):
        version = re.search(r'^version = "(.+?)"', PROJECT, re.M).group(1)
        skill = re.search(r'^  version: "(.+)"$', (ROOT / "SKILL.md").read_text(encoding="utf-8"), re.M).group(1)
        self.assertEqual(version, f"{skill}.0")
        run = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_short.py"), "--version"],
                             capture_output=True, text=True)
        self.assertEqual((run.returncode, run.stdout.strip()), (0, f"shorts-qa {version}"))

    def test_no_other_packages_are_needed(self):
        self.assertIn("\ndependencies = []\n", PROJECT)
        self.assertNotIn("optional-dependencies", PROJECT)

    def test_it_cannot_be_uploaded_by_accident(self):
        # Remove this test on purpose when it is ready for PyPI.
        self.assertIn('\n    "Private :: Do Not Upload",', PROJECT)


if __name__ == "__main__":
    unittest.main()
