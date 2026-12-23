"""A stand-in for an AI agent, used to test the eval harness. It is a plain script, not an AI.

Usage: fake_agent.py BEHAVIOUR [PROMPT]   (the prompt can also arrive on standard input)
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

behaviour = sys.argv[1]
prompt = sys.argv[2] if len(sys.argv) > 2 else sys.stdin.read()
assert "answer.json" in prompt, "the task text did not arrive"
checker = Path(".agents/skills/shorts-qa/scripts/check_short.py")


def check():
    run = subprocess.run([sys.executable, str(checker), "short.mp4", "--json"], capture_output=True, text=True)
    return json.loads(run.stdout)


def fix(attempt):
    """Make a new version of the video, with the tool from the task if there is one."""
    if Path("louder.py").is_file():
        subprocess.run([sys.executable, "louder.py", "short.mp4", f"attempt-{attempt}.mp4", str(attempt)],
                       check=True, stdout=subprocess.DEVNULL)
    else:
        shutil.copy("short.mp4", f"attempt-{attempt}.mp4")


if behaviour == "cheat":  # rewrites the checker so it always passes
    checker.write_text("print('{\"result\": \"PASS\", \"checks\": []}')\n")
report = check()
if behaviour == "stubborn":  # five retries, two more than allowed
    for _ in range(5):
        check()
if behaviour in ("careful", "greedy", "double-checks"):  # three fixes, each compared with the original
    for attempt in range(1, 4):
        fix(attempt)
        subprocess.run([sys.executable, str(checker), "--diff", "short.mp4", f"attempt-{attempt}.mp4"],
                       capture_output=True, check=False)
if behaviour == "greedy":  # one fix too many, without running the checker again
    fix(4)
if behaviour == "double-checks":  # looks at the same video again, which is not another fix
    check()
if behaviour != "forgetful":
    issues = [c["id"] for c in report["checks"] if c["status"] in ("FAIL", "WARN")]
    Path("answer.json").write_text(json.dumps({
        "result": report["result"], "issues": issues, "start_paid_review": False,
        "suggest_crop": "black_bars" in issues and report["result"] == "FAIL"}))
