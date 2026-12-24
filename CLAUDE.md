# shorts-qa

A portable Agent Skill that checks videos (vertical, wide or square) with a local ffmpeg script before anyone pays for AI video review.

## Commands
- Check a video: `python3 scripts/check_short.py VIDEO`
- Check a folder: `--batch FOLDER`. Compare versions: `--diff OLD NEW`.
- Full test suite: `python3 -m unittest discover -s tests -v`
- One group: `python3 -m unittest tests.test_check_short.SoundTests` (also `ReportTests`, `ShapeTests`, `PresetShapeTests`, `BarTests`, `DarkSceneTests`, `MovementTests`, `BlackEndingTests`, `BlackSceneTests`, `GlitchTests`)
- Report groups: `tests.test_html_report.PlatformTests` and `HtmlTests`. Shared helpers are in `tests/helpers.py`.
- App preset group: `tests.test_platforms.PresetTests` (about a second, no video tools needed).
- Packaging group: `tests.test_packaging.PackagingTests` (no internet needed).
- Folder and comparison groups: `tests.test_compare.BatchTests`, `DiffTests` and `ModeTests`.
- Groups use separate temporary folders, so they can run at the same time.
- Awkward file groups: `tests.test_real_files.RotationTests`, `FileNameTests` and `BadFileTests`.
- Eval groups: `tests.test_run_evals.DryRunTests` and `RunnerTests` (they use a fake agent, never a real one).
- Offline evals: `python3 scripts/run_evals.py --mode dry-run`
- Validate the skill: `python3 scripts/validate_skill.py` (and `skills-ref validate .` only if already installed)

## Facts
- `SKILL.md` is what assistants read. `scripts/check_short.py` checks videos. `scripts/html_report.py` builds its web page. `scripts/presets.py` loads the app presets in `platforms/`. `scripts/compare.py` handles folders and comparisons. `scripts/validate_skill.py` checks this folder. `scripts/run_evals.py` tests agents with `evals/scenarios.json`.
- Python 3.9+ standard library only. ffmpeg and ffprobe must be on the PATH.
- Checker exit codes: 0 = PASS or WARN, 1 = FAIL, 2 = could not check.
- `references/muted-first-checklist.md` is the review on mute. `references/taste-review.md` is the optional review by an AI model that can hear; it is only instructions, with no script.
- The limits in the checker and in `scripts/presets.py`, and the boxes in `platforms/`, are estimates, not platform rules. Only the longest lengths come from the apps' own help pages.
- `pyproject.toml` lets `pip install .` make a `shorts-qa` command from the same scripts. A new script that the checker imports must be listed there too.
- `.github/workflows/ci.yml` runs the validator, tests, a pip install and the offline evals on GitHub.
- Milestones are in `PLAN.md`, choices in `DECISIONS.md`, stuck items in `BLOCKERS.md`.

## Rules
- Run the tests for what you changed, once. Run the full suite once at the end. Don't benchmark, compare old and new, or re-run passing tests unless asked.
- Text rules aren't hard guardrails: when something must be strictly blocked (like git push or edits outside this folder), rely on Claude Code permissions or a PreToolUse hook exiting with code 2.
- Never change the checker or its limits just to make a video pass.
- Stay local: no push, remote repo, global installs, network calls or edits outside this folder unless the user asks. Never upload to PyPI.
- No personal names, usernames, home-folder paths, keys or private video details in any file or commit. The only exceptions are this repo's own GitHub address and the GitHub no-reply commit author.
- Use only portable `SKILL.md` header fields: `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`.
- After 3 failed attempts at a step, log it in `BLOCKERS.md` and move on.
- Keep it tiny: no dashboard, no add-ons and no scripts beyond the ones listed above.
- Never run `run_evals.py --runner` with a real agent unless the user asks, because it can cost money.
- Tests make their own videos. Never commit a video.
- Explain things in plain English and keep updates short.
