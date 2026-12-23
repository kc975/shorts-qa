# v0.3 summary

v0.3 is built, tested and saved on this computer only, on a branch called `feat/v0.3`. Nothing was put online.

## The 4 commits (save points)

1. **Tell black bars from dark scenes and black backgrounds.** Only clear bars FAIL now. Night scenes, or text on black, get at most a WARN that explains why. New options: `--bar-check auto|strict|off` and `--min-bar`. Reports now list every setting that was changed, so nobody can quietly switch a check off.
2. **Add platform presets and a one-file HTML report.** `--platform shorts|reels|tiktok` moves the safe-zone boxes. `--html` saves a web page with a fix list, a timeline, and frames with boxes you can switch on and off.
3. **Add folder audits and before/after comparison.** `--batch FOLDER` ranks a whole folder, with the most work first. `--diff OLD NEW` shows what was fixed, what is still there and what got worse.
4. **Add skill evals, update docs and CI.** Six made-up situations that test whether an AI agent follows the skill's rules, plus this summary.

## Test results

| Check | Result |
|---|---|
| Full test suite | 56 of 56 passed |
| Offline evals (`--mode dry-run`) | 6 of 6 scenarios, 29 of 29 checks passed |
| `validate_skill.py` | VALID (`SKILL.md` is 104 lines, limit 500) |
| Privacy scan of files, pictures and commit history | Nothing personal found. The only email addresses are a placeholder and Claude's public no-reply address. |

Run on macOS with Python 3.9 and ffmpeg 9. The test groups ran side by side to save time.

## Limitations

- **No real footage yet.** Every limit was set using made-up clips.
- **No real AI agent was tested.** The offline evals prove the grading works, using a small fake agent. They say nothing yet about how well Claude Code or Codex follows the skill.
- **Safe-zone boxes are estimates.** They have not been compared with the real apps.
- **Black on all four sides is only a WARN.** The script can't tell a shrunken video from a picture placed on black.
- **Blurred or coloured bars are not detected,** and cuts in very dark footage are easy to miss.
- **The GitHub Actions file has never run.** GitHub will use an older ffmpeg than this computer.
- **The official `skills-ref` validator was not run,** because it isn't installed.

## Blockers

None. The README still says human review is "pending".

## Check these 3 things on real videos

Open a terminal inside this folder first.

1. **Dark scenes:** run `python3 scripts/check_short.py YOUR_VIDEO --html` on your darkest video and on one with real black bars. The dark one should not FAIL for bars. The other one should.
2. **Safe zones:** open `shorts-qa-frames/shorts-qa-report.html`. It shows the last video you checked with `--html`. Compare the boxes with that same video on your phone. Note any box that is in the wrong place.
3. **Before and after:** run `python3 scripts/check_short.py --diff OLD_VIDEO NEW_VIDEO` on two versions of the same Short. Does it match the changes you know you made?
