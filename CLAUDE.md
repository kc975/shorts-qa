# shorts-qa

A portable Agent Skill that checks vertical short videos (1080x1920) with a local ffmpeg script before anyone pays for AI video review.

## Commands
- Check a video: `python3 scripts/check_short.py VIDEO`
- Full test suite: `python3 -m unittest discover -s tests -v`
- One test: `python3 -m unittest tests.test_check_short.CheckerTests.test_duration_limits`
- Validate the skill, only if already installed: `skills-ref validate .`

## Facts
- `SKILL.md` is what assistants read. `scripts/check_short.py` is the only script that ships.
- Python 3.9+ standard library only. ffmpeg and ffprobe must be on the PATH.
- Exit codes: 0 = PASS, 1 = FAIL, 2 = could not check.
- Milestones are in `PLAN.md`, choices in `DECISIONS.md`, stuck items in `BLOCKERS.md`.

## Rules
- Run the tests for what you changed, once. Run the full suite once at the end. Don't benchmark, compare old and new, or re-run passing tests unless asked.
- Text rules aren't hard guardrails: when something must be strictly blocked (like git push or edits outside this folder), rely on Claude Code permissions or a PreToolUse hook exiting with code 2.
- Never change the checker or its limits just to make a video pass.
- Stay local: no push, remote repo, global installs, network calls or edits outside this folder unless the user asks.
- No personal names, usernames, home-folder paths, keys or private video details in any file or commit.
- Use only portable `SKILL.md` header fields: `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`.
- After 3 failed attempts at a step, log it in `BLOCKERS.md` and move on.
- Keep it tiny: no dashboard and no extra scripts.
- Explain things in plain English and keep updates short.
