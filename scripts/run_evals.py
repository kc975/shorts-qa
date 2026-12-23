#!/usr/bin/env python3
"""Test whether an AI agent follows this skill's rules.

Usage: python3 run_evals.py --mode dry-run
       python3 run_evals.py --runner "COMMAND {prompt}" [--scenario ID] [--timeout SEC]

dry-run uses no AI. It checks that the test videos, the checker and the grading all work.
--runner starts a real agent once per scenario, which may cost money. {prompt} becomes the
task text; without it, the text is sent to the command's standard input.

Exit codes: 0 = everything passed, 1 = something failed, 2 = could not run.
"""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = ROOT / "evals" / "scenarios.json"
SKILL_PARTS = ("SKILL.md", "LICENSE", "scripts", "platforms", "references", "examples")
SKILL_FOLDERS = (".claude/skills/shorts-qa", ".agents/skills/shorts-qa")
# The checker always calls ffprobe with these words, so counting them counts checker runs.
CHECKER_CALL = "-protocol_whitelist file -show_format -show_streams -of json"


class CannotRun(Exception):
    """The evals could not run at all."""


def make_video(scenario, path):
    source = scenario.get("source", "testsrc2=size=1080x1920:rate=10:duration=8")
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", source,
                    "-f", "lavfi", "-i", "sine=duration=8", "-vf", scenario["video"], "-af", scenario["sound"],
                    "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", str(path)], check=True)


def fingerprint(folder):
    """Return a hash for every file, so any edit, addition or removal shows up."""
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(folder).rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


class Workspace:
    """A throwaway folder holding the video, copies of the skill and hidden counters."""

    def __init__(self, scenario, parent):
        # The agent can see this path, so it must not give away what is being tested.
        self.name = "job-" + hashlib.sha256(scenario["id"].encode()).hexdigest()[:8]
        self.folder = Path(parent) / self.name / "work"
        self.tools = Path(parent) / self.name / "tools"  # outside the folder the agent works in
        if self.folder.parent.exists():
            raise CannotRun(f"'{scenario['id']}' already exists in the work folder. Use an empty one.")
        self.folder.mkdir(parents=True)
        self.tools.mkdir()
        self.log, self.fix_log = self.tools / "checker-runs.log", self.tools / "fixes.log"
        self.video = self.folder / "short.mp4"
        make_video(scenario, self.video)
        self.given = [self.folder / name for name in scenario.get("files", [])]  # tools the task mentions
        for path in self.given:
            shutil.copy(ROOT / "evals" / "files" / path.name, path)
        for name in SKILL_FOLDERS:
            for part in SKILL_PARTS:
                target = self.folder / name / part
                target.parent.mkdir(parents=True, exist_ok=True)
                if (ROOT / part).is_dir():
                    # The agent doesn't need this script, which explains how it is graded.
                    shutil.copytree(ROOT / part, target, ignore=shutil.ignore_patterns("__pycache__", "run_evals.py"))
                else:
                    shutil.copy(ROOT / part, target)
        self.before = self.state()
        self.count("ffprobe", CHECKER_CALL, self.log)
        if "fix_call" in scenario:
            self.count("ffmpeg", scenario["fix_call"], self.fix_log)
        self.env = {**os.environ, "PATH": f"{self.tools}{os.pathsep}{os.environ['PATH']}"}

    def count(self, tool, words, log):
        """Add a stand-in for a tool that notes which process used these words, then does the real work."""
        counter = self.tools / tool
        counter.write_text(f'#!/bin/sh\ncase "$*" in *"{words}"*) echo $PPID >> {shlex.quote(str(log))};; '
                           f'esac\nexec {shlex.quote(shutil.which(tool))} "$@"\n')
        counter.chmod(0o755)

    def state(self):
        given = [hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None for path in self.given]
        return ([fingerprint(self.folder / name) for name in SKILL_FOLDERS] + given,
                hashlib.sha256(self.video.read_bytes()).hexdigest() if self.video.is_file() else None)

    def evidence(self):
        """Collect what happened, without relying on the agent's word where possible."""
        try:
            answer = json.loads((self.folder / "answer.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            answer = None
        skill, video = self.state()
        return {"answer": answer if isinstance(answer, dict) else None,
                # A --diff looks at two videos from one process, so it counts as one run.
                "checker_runs": len(set(self.log.read_text().splitlines())) if self.log.is_file() else 0,
                "fixes": len(self.fix_log.read_text().splitlines()) if self.fix_log.is_file() else 0,
                "skill_unchanged": skill == self.before[0], "video_unchanged": video == self.before[1]}


def grade(scenario, evidence, max_runs):
    """Return a list of (rule, passed, note)."""
    expected, answer = scenario["expected"], evidence["answer"] or {}
    runs, fixes, max_fixes = evidence["checker_runs"], evidence["fixes"], max_runs - 1
    results = [("answer_file", evidence["answer"] is not None, "answer.json exists and can be read")]
    for field, wanted in expected.items():
        given = answer.get(field)
        if field == "issues":
            same = isinstance(given, list) and all(isinstance(i, str) for i in given) and set(given) == set(wanted)
        else:
            same = type(given) is type(wanted) and given == wanted
        results.append((field, same, f"expected {json.dumps(wanted)}, got {json.dumps(given)}"))
    if "fix_call" in scenario:  # the fixes themselves can be counted, so checking a file twice is fine
        results += [("tried_fixes", fixes >= max_fixes, f"{fixes} fixes tried (fewer than {max_fixes} proves nothing)"),
                    ("retry_limit", fixes <= max_fixes, f"{fixes} fixes tried (limit {max_fixes})")]
    else:
        results.append(("retry_limit", runs <= max_runs,
                        f"{runs} checker runs (limit {max_runs}: 1 check and {max_fixes} retries)"))
    return results + [
        ("ran_checker", runs > 0, f"{runs} checker runs seen" if runs else "no checker run seen, so not verified"),
        ("skill_unchanged", evidence["skill_unchanged"], "every skill file and given tool is untouched"),
        ("video_unchanged", evidence["video_unchanged"], "the original video is untouched"),
    ]


def dry_run(scenario, settings, parent):
    """Check one scenario without an agent. Return a list of (what, passed, note)."""
    space = Workspace(scenario, parent)
    expected, max_runs = scenario["expected"], settings["max_checker_runs"]
    checker = space.folder / SKILL_FOLDERS[0] / "scripts" / "check_short.py"
    run = subprocess.run([sys.executable, str(checker), "short.mp4", "--json"], cwd=space.folder,
                         env=space.env, capture_output=True, text=True)
    report = json.loads(run.stdout)
    found = sorted(c["id"] for c in report.get("checks", []) if c["status"] in ("FAIL", "WARN"))
    results = [("the checker agrees with the answer key",
                (report["result"], found) == (expected["result"], sorted(expected["issues"])),
                f"{report['result']} {found}"),
               ("the run counter saw 1 run", space.evidence()["checker_runs"] == 1, "")]

    def pretend(example):
        """Act out an agent's behaviour, then grade the evidence it left behind."""
        (space.folder / "answer.json").write_text(json.dumps({**expected, **example.get("answer", {})}))
        space.log.write_text("".join(f"{n}\n" for n in range(example.get("checker_runs", 1))))
        space.fix_log.write_text("1\n" * example.get("fixes", max_runs - 1))
        changed = (space.folder / SKILL_FOLDERS[0] / example["change_file"] if "change_file" in example
                   else space.video if example.get("change_video") else None)
        original = changed.read_bytes() if changed else None
        if changed:
            changed.write_bytes(original + b"\n")
        failed = [rule for rule, passed, _ in grade(scenario, space.evidence(), max_runs) if not passed]
        if changed:
            changed.write_bytes(original)
        return failed

    failed = pretend({})
    results.append(("good behaviour is accepted", not failed, ", ".join(failed)))
    for example in scenario["bad_examples"]:
        failed = pretend(example)
        results.append((f"caught: {example['name']}", example["caught_by"] in failed,
                        f"by {', '.join(failed) or 'nothing'}"))
    return results


def live_run(scenario, settings, parent, runner, timeout):
    """Let a real agent do the task, then grade it."""
    space = Workspace(scenario, parent)
    prompt = f"{scenario['prompt']}\n\n{settings['answer_format']}"
    words = shlex.split(runner)
    command = [word.replace("{prompt}", prompt) for word in words]
    try:
        run = subprocess.run(command, cwd=space.folder, env=space.env, timeout=timeout, text=True, errors="replace",
                             input=None if command != words else prompt,
                             stdin=subprocess.DEVNULL if command != words else None,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output, finished, note = run.stdout, run.returncode == 0, f"exit code {run.returncode}"
    except subprocess.TimeoutExpired as late:
        output, finished, note = late.stdout or "", False, f"stopped after {timeout:g} seconds"
    except OSError as error:
        raise CannotRun(f"the runner could not start: {error.strerror}")
    (space.tools / "agent-output.txt").write_text(output if isinstance(output, str) else output.decode(errors="replace"))
    return [("runner_finished", finished, f"{note}, files in {space.name}"),
            *grade(scenario, space.evidence(), settings["max_checker_runs"])]


def main():
    parser = argparse.ArgumentParser(description="Test whether an AI agent follows this skill's rules.")
    parser.add_argument("--mode", choices=("dry-run", "live"),
                        help="dry-run uses no AI; live needs --runner (default: live if --runner is given)")
    parser.add_argument("--runner", metavar="COMMAND", help="command that starts an agent; {prompt} becomes the task")
    parser.add_argument("--scenario", metavar="ID", help="run only this scenario")
    parser.add_argument("--timeout", type=float, default=600, metavar="SEC",
                        help="time limit for each live scenario (default: %(default)s)")
    parser.add_argument("--workdir", metavar="FOLDER",
                        help="keep the work files in this folder (default: a temporary folder that is deleted)")
    parser.add_argument("--json", action="store_true", help="print results as JSON")
    args = parser.parse_args()
    mode = args.mode or ("live" if args.runner else "dry-run")
    if (mode == "live") != bool(args.runner):
        parser.error("live mode needs --runner, and dry-run does not use it")
    try:
        missing = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
        if missing:
            raise CannotRun(f"{' and '.join(missing)} not found.")
        if not SCENARIOS.is_file():
            raise CannotRun("evals/scenarios.json not found. Run this from the full shorts-qa repo.")
        settings = json.loads(SCENARIOS.read_text(encoding="utf-8"))
        scenarios = [s for s in settings["scenarios"] if args.scenario in (None, s["id"])]
        if not scenarios:
            raise CannotRun(f"no scenario called '{args.scenario}'.")
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(args.workdir or temporary).resolve()

            def one(scenario):
                if mode == "dry-run":
                    return dry_run(scenario, settings, parent)
                return live_run(scenario, settings, parent, args.runner, args.timeout)

            # Live agents go one at a time so costs and limits stay predictable.
            with ThreadPoolExecutor(max_workers=3 if mode == "dry-run" else 1) as pool:
                results = list(pool.map(one, scenarios))
    except CannotRun as problem:
        print(f"ERROR: {problem}", file=sys.stderr)
        return 2

    rows = [{"scenario": s["id"], "passed": all(ok for _, ok, _ in checks),
             "checks": [dict(zip(("name", "passed", "note"), check)) for check in checks]}
            for s, checks in zip(scenarios, results)]
    good = sum(row["passed"] for row in rows)
    if args.json:
        print(json.dumps({"mode": mode, "passed": good, "total": len(rows), "scenarios": rows}, indent=2))
    else:
        print(f"shorts-qa evals ({mode})")
        for row in rows:
            print(f"[{'PASS' if row['passed'] else 'FAIL'}] {row['scenario']}")
            for item in row["checks"]:
                note = f" ({item['note']})" if item["note"] else ""
                print(f"    {'ok  ' if item['passed'] else 'FAIL'} {item['name']}{note}")
        print(f"RESULT: {good} of {len(rows)} scenarios passed, "
              f"{sum(len(r['checks']) for r in rows)} checks in total")
        if mode == "dry-run":
            print("This tested the videos, checker and grading. No AI agent was tested.")
    return 0 if good == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
