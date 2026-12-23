"""Tests for the skill validator. Each one breaks a copy of the skill in one way."""
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from run_evals import SKILL_PARTS  # noqa: E402
from validate_skill import validate  # noqa: E402

TMP_PARENT = ROOT / "tests" / "tmp"


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        TMP_PARENT.mkdir(exist_ok=True)
        tmp = Path(tempfile.mkdtemp(dir=TMP_PARENT))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        # The folder name must match, whatever this repo's own folder is called.
        self.copy = tmp / "shorts-qa"
        shutil.copytree(ROOT, self.copy, ignore=shutil.ignore_patterns("tests", "tmp", ".*", "__pycache__"))

    def change(self, old, new):
        page = self.copy / "SKILL.md"
        text = page.read_text(encoding="utf-8")
        self.assertIn(old, text)
        page.write_text(text.replace(old, new, 1), encoding="utf-8")

    def assert_problem(self, text):
        folder = self.copy
        self.assertTrue(any(text in problem for problem in validate(folder)), validate(folder))

    def test_this_skill_is_valid(self):
        self.assertEqual(validate(self.copy), [])

    def test_folder_name_must_match(self):
        self.copy = self.copy.rename(self.copy.with_name("other-name"))
        self.assert_problem("but the folder is")

    def test_broken_app_preset(self):
        (self.copy / "platforms" / "app.json").write_text("{}")
        self.assert_problem("platforms/app.json: it needs exactly these fields")

    def test_install_commands_copy_every_part(self):
        commands = re.findall(r"cp -R (.+) \"\$DEST\"", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertEqual([command.split() for command in commands], [list(SKILL_PARTS)] * 2)

    def test_bad_names(self):
        self.change("name: shorts-qa", "name: Shorts--QA")
        self.assert_problem("lowercase letters")
        self.change("name: Shorts--QA", "name: " + "a" * 65)
        self.assert_problem("65 characters (limit 64)")

    def test_long_description(self):
        self.change('description: "', 'description: "' + "x" * 1024)
        self.assert_problem("(limit 1024)")

    def test_unknown_field_and_bad_header(self):
        self.change("license: MIT", "licence: MIT")
        self.assert_problem("'licence' is not part of the standard")
        self.change("licence: MIT", "license: MIT: yes")
        self.assert_problem("double quotes")

    def test_long_body(self):
        page = self.copy / "SKILL.md"
        page.write_text(page.read_text(encoding="utf-8") + "line\n" * 500, encoding="utf-8")
        self.assert_problem("(limit 500)")

    def test_broken_and_escaping_links(self):
        page = self.copy / "README.md"
        page.write_text("[a](missing.md) ![b](../../outside.png)", encoding="utf-8")
        self.assert_problem("'missing.md' is broken")
        self.assert_problem("leaves the skill folder")


if __name__ == "__main__":
    unittest.main()
