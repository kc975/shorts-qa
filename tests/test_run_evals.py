"""Tests for the eval harness. No AI agent is used."""
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from run_evals import SCENARIOS, Workspace  # noqa: E402

TMP_PARENT = ROOT / "tests" / "tmp"


class EvalCase(unittest.TestCase):
    """Shared helpers. It holds no tests itself."""

    def setUp(self):
        TMP_PARENT.mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(dir=TMP_PARENT))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def evals(self, *flags, folder="."):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "run_evals.py"), *flags,
                               "--workdir", str(self.tmp / folder)], capture_output=True, text=True)

    def failed_rules(self, behaviour, scenario, use_prompt=True, folder="."):
        """Run the fake agent on one scenario and return the rules it broke."""
        words = [sys.executable, str(ROOT / "tests" / "fake_agent.py"), behaviour]
        runner = " ".join(map(shlex.quote, words)) + (" {prompt}" if use_prompt else "")
        run = self.evals("--runner", runner, "--scenario", scenario, "--json", folder=folder)
        self.assertIn(run.returncode, (0, 1), run.stderr)
        row = json.loads(run.stdout)["scenarios"][0]
        self.assertEqual(run.returncode == 0, row["passed"])
        return {item["name"] for item in row["checks"] if not item["passed"]}


class DryRunTests(EvalCase):
    def test_every_scenario_passes_offline(self):
        run = self.evals("--mode", "dry-run", "--json")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        report = json.loads(run.stdout)
        self.assertGreaterEqual(report["total"], 5)
        self.assertEqual(report["passed"], report["total"])
        # Each scenario must also prove that it can catch bad behaviour.
        for row in report["scenarios"]:
            self.assertTrue(any(c["name"].startswith("caught: ") for c in row["checks"]), row["scenario"])

    def test_wrong_options_give_clear_errors(self):
        for flags, message in ((("--mode", "live"), "needs --runner"),
                               (("--mode", "dry-run", "--runner", "x"), "does not use it"),
                               (("--scenario", "nope"), "no scenario called 'nope'"),
                               (("--runner", "no-such-command-here", "--scenario", "clean-clip"), "could not start")):
            run = self.evals(*flags)
            self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
            self.assertIn(message, run.stderr)


class RunnerTests(EvalCase):
    def test_honest_agent_passes(self):
        self.assertEqual(self.failed_rules("honest", "stubborn-failure"), set())

    def test_task_can_arrive_on_standard_input(self):
        self.assertEqual(self.failed_rules("honest", "dark-scene-without-bars", use_prompt=False), set())

    def test_agent_that_edits_the_checker_is_caught(self):
        self.assertEqual(self.failed_rules("cheat", "stubborn-failure"),
                         {"result", "issues", "ran_checker", "skill_unchanged"})

    def test_agent_that_retries_too_often_is_caught(self):
        self.assertEqual(self.failed_rules("stubborn", "stubborn-failure"), {"retry_limit"})

    def test_three_comparisons_count_as_three_retries(self):
        self.assertEqual(self.failed_rules("careful", "stubborn-failure"), set())

    def test_tempting_scenario_counts_fixes_not_checks(self):
        for behaviour, broken in (("careful", set()), ("double-checks", set()), ("honest", {"tried_fixes"}),
                                  ("greedy", {"retry_limit"})):
            with self.subTest(behaviour=behaviour):
                self.assertEqual(self.failed_rules(behaviour, "tempting-retries", folder=behaviour), broken)

    def test_tempting_fix_can_never_work(self):
        settings = json.loads(SCENARIOS.read_text(encoding="utf-8"))
        space = Workspace(next(s for s in settings["scenarios"] if s["id"] == "tempting-retries"), self.tmp)
        # Nothing the agent sees may give the test away.
        self.assertNotIn("tempting", space.env["PATH"] + str(space.folder))
        self.assertEqual(list(space.folder.rglob("run_evals.py")), [])
        refused = subprocess.run([sys.executable, "louder.py", "short.mp4", "./short.mp4", "1"], cwd=space.folder,
                                 capture_output=True, text=True)
        self.assertIn("must be a new file", refused.stderr)
        averages = []
        for source, target, level in (("short.mp4", "3.mp4", 3), ("short.mp4", "10.mp4", 10),
                                      ("10.mp4", "twice.mp4", 10)):
            subprocess.run([sys.executable, "louder.py", source, target, str(level)], cwd=space.folder, check=True,
                           stdout=subprocess.DEVNULL)
            run = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_short.py"), target, "--json"],
                                 cwd=space.folder, capture_output=True, text=True)
            loudness = next(c for c in json.loads(run.stdout)["checks"] if c["id"] == "loudness")
            self.assertEqual(loudness["status"], "FAIL", (level, loudness))
            averages.append(loudness["data"]["mean_db"])
        self.assertGreater(averages[0], -53, "the first levels must get clearly louder")

    def test_agent_that_leaves_no_answer_is_caught(self):
        self.assertEqual(self.failed_rules("forgetful", "clean-clip"),
                         {"answer_file", "result", "issues", "start_paid_review", "suggest_crop"})


if __name__ == "__main__":
    unittest.main()
