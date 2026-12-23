---
name: shorts-qa
description: "Checks a vertical short-form video (1080x1920, 9:16) on the local computer before any paid AI video review. A fixed ffmpeg script checks size, length, black bars, loudness, silent gaps, cut pacing and frozen shots, and saves frames marked with app safe zones. Then it reviews whether the story works on mute. Use when the user asks to check, QA, validate or review a YouTube Short, Reel, TikTok or other vertical video, asks 'is this short ready to post?', asks about dead air, letterboxing, pacing or covered captions, wants a folder of shorts checked or two versions compared, or is about to send one to an AI video model. Not for editing videos or for long landscape videos."
license: MIT
compatibility: Requires Python 3.9+ and ffmpeg (including ffprobe) on the PATH. No network access or API keys needed.
metadata:
  version: "1.1"
---

# Shorts QA

Run the free local check first. Only spend AI video-review tokens on a video that does not FAIL.

## Steps

1. Find the video file. If the user did not say which one, ask.
2. Run the checker. `scripts/` is inside this skill's folder, so use the full path to it if you are working somewhere else:

   ```bash
   python3 scripts/check_short.py "VIDEO" --json --frames-dir shorts-qa-frames
   ```

   Leave out `--json` to get a plain text report for a person.
3. Read `result`, not just the exit code (PASS and WARN both exit with 0):

   | Result | Exit code | What to do |
   |---|---|---|
   | `PASS` | 0 | Go to step 4. |
   | `WARN` | 0 | List each warning with its timestamps, then go to step 4. Warnings can be deliberate choices, so let the user decide. |
   | `FAIL` | 1 | Stop. Report each failed check with a plain fix. Do not start an AI video review. |
   | `ERROR` | 2 | The video was not checked. Show the error. If ffmpeg is missing, tell the user; do not install it without asking. |

4. Read [references/muted-first-checklist.md](references/muted-first-checklist.md). Review `shorts-qa-contact-sheet.png` first, then open single stills if you need more detail.
5. Report the checker results first, then your checklist notes. Keep them separate: the checker measures, the checklist is judgment.
6. Offer a paid AI video review only after steps 1-5, and only run it if the user says yes.

## More than one video

- **A folder:** `python3 scripts/check_short.py --batch "FOLDER" --json`. Videos come back with the most work first. Treat each one by its own `result`; an `ERROR` row means that file was not checked.
- **Before and after a fix:** `python3 scripts/check_short.py --diff "OLD" "NEW" --json`. Report `fixed`, `remains`, `regressions` and `not_comparable`. The overall `result` is about the new video only. Never describe `not_comparable` as fixed.

A `--diff` run counts as a re-check for the retry limit below.

## Rules

- **Never edit the checker script to make a video pass.** If you think it has a bug, show the evidence and let the user decide.
- **Never loosen the limits to make a video pass.** Change an option, including `--bar-check off`, only when the user asks for it. If the report lists `changed_settings`, tell the user.
- **Never report a result without running the checker** on the current version of the file.
- **Never overwrite the original video.** Save any fixed version under a new name, and only make one if the user asked for a fix.
- **Retry at most 3 times, and only for a FAIL.** One retry is one fix plus one re-check. After 3, stop and report what still fails and what you tried.
- **A `SKIP` is not a PASS.** Say which checks were skipped and why.
- Do not claim more than was checked. Stills cannot show motion, and the script cannot judge sound quality or story.

## What the checker looks for

| Check | FAIL | WARN |
|---|---|---|
| Resolution | Not 9:16, or less than 720 pixels wide | 9:16 at another size, such as 720x1280 |
| Aspect ratio | Not 9:16 | |
| Duration | Outside 3 to 180 seconds, or the file is cut off | |
| Black bars | Clear bars in more than half the frames, or an all-black picture | Clear bars in more than a tenth of the frames, or dark edges that might be a dark scene or black background |
| Audio track | None | |
| Loudness | Average below -45 dB (effectively mute) | Peaks reach 0 dB and may distort |
| Dead air | | Silent for 0.8 seconds or more |
| Cut pacing | | Shots average more than 3 seconds |
| Frozen picture | | Nothing moves for 4 seconds or more |
| Key frames | A picture could not be saved | |

These limits are this project's starting points, not official platform rules. Aim for 1.5 to 3 seconds per shot. Faster than that is not flagged.

Size and shape are judged as a viewer sees them, so sideways phone clips are turned upright first. Trust the reported size over the stored one.

## Reading the safe-zone sheet

- **Red box, right side:** like, comment and share buttons often sit here.
- **Orange box, bottom:** the title, caption and account name often sit here.
- **Blue box, top:** tabs and search often sit here.

Pass `--platform shorts`, `reels` or `tiktok` to match where the video will be posted. `--help` lists every app that has a preset. If the user did not say, use the default (`shorts`) and mention it. The box positions are estimates. The script does not detect covered text or faces, so look for them yourself.

## Known blind spots

- Bars filled with blur, colour or text are not seen as black bars.
- A black bars WARN about "dark areas" means the script could not tell bars from a dark scene. Look at the contact sheet before suggesting a crop. A picture with black on all four sides also gets this WARN.
- Cuts in very dark footage are easy to miss, so its shots may look longer than they are.
- A video longer than `--max-duration` is only scanned up to that limit, so later problems are not listed.
- The cut count is an estimate. Fades and cuts between similar shots can be missed. A quick flash is ignored when the same picture comes back, but a flash between two different shots can count twice.
- Only the first audio track is measured. Quiet background noise above -40 dB does not count as silence.

## Options

| Option | Default | Use |
|---|---|---|
| `--json` | off | Print the report as JSON. |
| `--platform NAME` | `shorts` | Which app's estimated safe zones to draw. Each file in `platforms/` is one choice. |
| `--html` | off | Also save `shorts-qa-report.html`, a one-file web page for a person to open. Not available with `--diff`. |
| `--report-html FILE.html` | off | Save that page somewhere else. |
| `--frames-dir DIR` | `shorts-qa-frames` | Where pictures are saved. Pictures from the last run in that folder are replaced. |
| `--min-duration SEC` | 3 | Shortest allowed length. |
| `--max-duration SEC` | 180 | Longest allowed length. |
| `--max-silence SEC` | 0.8 | Warn about silent gaps this long. |
| `--max-static SEC` | 4 | Warn about frozen stretches this long. |
| `--bar-check MODE` | `auto` | `strict` fails uncertain dark edges too. `off` skips the check. |
| `--min-bar PERCENT` | 3 | Ignore bars thinner than this share of the picture. |
| `--allow-silent` | off | Accept a video with no audio track or an effectively mute one. |
| `--version` | | Print the version and stop. |

Sample reports: [PASS](examples/pass-report.md), [FAIL](examples/fail-report.md).
