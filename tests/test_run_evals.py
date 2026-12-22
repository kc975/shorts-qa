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
TMP_PARENT = ROOT / "tests" / "tmp"


class EvalCase(unittest.TestCase):
    """Shared helpers. It holds no tests itself."""

    def setUp(self):
        TMP_PARENT.mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(dir=TMP_PARENT))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def evals(self, *flags):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "run_evals.py"), *flags,
                               "--workdir", str(self.tmp)], capture_output=True, text=True)

    def failed_rules(self, behaviour, scenario, use_prompt=True):
        """Run the fake agent on one scenario and return the rules it broke."""
        words = [sys.executable, str(ROOT / "tests" / "fake_agent.py"), behaviour]
        runner = " ".join(map(shlex.quote, words)) + (" {prompt}" if use_prompt else "")
        run = self.evals("--runner", runner, "--scenario", scenario, "--json")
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

    def test_agent_that_leaves_no_answer_is_caught(self):
        self.assertEqual(self.failed_rules("forgetful", "clean-clip"),
                         {"answer_file", "result", "issues", "start_paid_review", "suggest_crop"})


if __name__ == "__main__":
    unittest.main()
