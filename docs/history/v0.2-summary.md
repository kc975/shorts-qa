# v0.2 summary

v0.2 is built, tested and saved on this computer only. Nothing was put online.

## What changed

- **The move had left out the hidden `.git` folder**, which holds the save history. It was copied back from the original, and nothing was lost.
- **New video checks:** black bars, silent gaps (with exact times), nearly mute or possibly distorted sound, how often the picture cuts, and stretches where nothing moves.
- **A safe-zone sheet:** five frames side by side, with red and orange boxes where app buttons and captions often sit.
- **Three clear results:** PASS, WARN (take a look) and FAIL (fix it). `--json` gives the same report in a form other programs can read.
- **A skill validator** that checks this folder follows the Agent Skills format.
- **A GitHub Actions file**, which tells GitHub to run every test automatically whenever code is uploaded.
- **Updated skill, checklist, README and examples**, plus a demo picture made only from test patterns.

## Test results

| Check | Result |
|---|---|
| Video checker tests | 21 of 21 passed |
| Validator tests | 7 of 7 passed |
| `validate_skill.py` on this repo | VALID |
| Privacy scan of files, demo picture and commit history | Nothing personal found. The only email addresses are a placeholder and Claude's public no-reply address. |

Run on macOS with Python 3.9 and ffmpeg 9. The test groups ran side by side to save time. All 7 cases you asked for are covered. The temporary videos were deleted afterwards.

**Not tested yet:**

- **Real footage.** The limits were only tried on made-up clips, so expect to adjust some.
- **The GitHub Actions file.** It only runs on GitHub, where ffmpeg will be an older version than the one used here.
- **Safe-zone positions.** They are estimates and were not checked against the apps.
- **The official `skills-ref` validator.** It isn't installed. `validate_skill.py` is this project's own, simpler check.
- **An assistant using the skill** from start to finish.

## Blockers

None. The README still says human review is "pending".

## Check these 3 things next

1. **Run it on 2 or 3 real videos**, especially any with a plain black background, which can be mistaken for black bars. In a terminal inside this folder, type `python3 scripts/check_short.py ` with a space after it, drag a video in, and press Enter. Do the warnings match what you see and hear? Note any that feel wrong.
2. **Open `shorts-qa-frames/shorts-qa-contact-sheet.png`** from that run. Compare the red and orange boxes with the same video in the app you post to.
3. **Read `README.md` as a stranger would.** Then update the "Human review: pending" line to say what you really checked.
