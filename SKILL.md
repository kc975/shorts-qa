---
name: shorts-qa
description: "Checks a video on the local computer before it is posted or sent to a paid AI video review: vertical shorts (9:16), regular YouTube (16:9) or square posts (1:1). A fixed ffmpeg script checks size, length, black bars, black scenes, loudness, silent gaps, cut pacing and frozen shots, and saves frames marked with app safe zones. Then it reviews whether the story works on mute, and can guide an optional taste review of the voice, mouths, sound and story by an AI model that can hear. Use when the user asks to check, QA, validate or review a YouTube Short, Reel, TikTok, YouTube video or square post, asks 'is this short ready to post?', 'is this any good?' or 'why does this feel off?', asks about dead air, letterboxing, pacing or covered captions, wants a folder of shorts checked or two versions compared, or is about to send one to an AI video model. Not for editing videos."
license: MIT
compatibility: Requires Python 3.9+ and ffmpeg (including ffprobe) on the PATH. No network access or API keys needed.
metadata:
  version: "1.3.1"
---

# Shorts QA

Run the free local check first. Only spend AI video-review tokens on a video that does not FAIL.

## Steps

1. Find the video file. If the user did not say which one, ask.
2. Choose `--platform` by where the video will be posted (see [Choosing the app](#choosing-the-app)), then run the checker. `scripts/` is inside this skill's folder, so use the full path to it if you are working somewhere else:

   ```bash
   python3 scripts/check_short.py "VIDEO" --platform shorts --json --frames-dir shorts-qa-frames
   ```

   Leave out `--json` to get a plain text report for a person.
3. Read `result`, not just the exit code (PASS and WARN both exit with 0):

   | Result | Exit code | What to do |
   |---|---|---|
   | `PASS` | 0 | Go to step 4. |
   | `WARN` | 0 | List each warning with its timestamps, then go to step 4. Warnings can be deliberate choices, so let the user decide. |
   | `FAIL` | 1 | Stop. Report each failed check with a plain fix. Do not start an AI video review. |
   | `ERROR` | 2 | The video was not checked. Show the error. If ffmpeg is missing, tell the user; do not install it without asking. |

4. Read [references/muted-first-checklist.md](references/muted-first-checklist.md). Review `shorts-qa-contact-sheet.png` first, then open single stills if you need more detail. Then look at `shorts-qa-every-shot.jpg` for text or faces inside the coloured boxes. It has a picture from each shot, in order, and `shot_times` in the JSON says when each one is.
5. Report the checker results first, then your checklist notes. Keep them separate: the checker measures, the checklist is judgment. Pass on the `not_checked` list too, and say which parts you looked at yourself.
6. The checker can't tell whether a video is any good. If the user wants to know that, or says it feels off, follow [references/taste-review.md](references/taste-review.md). It needs an AI model that can hear. Do it only after steps 1-5, and ask before the video leaves this computer or costs money.

## Choosing the app

| `--platform` | Shape | Use it for |
|---|---|---|
| `shorts`, `reels`, `tiktok` | 1080x1920 | Vertical videos |
| `youtube` | 1920x1080 or larger | Regular YouTube, courses and demos. Allows up to an hour, and longer shots, pauses and still parts. |
| `square` | 1080x1080 | Square feed posts and ads |

If the user did not say where it will be posted, use `shorts` and mention it. If that fails on the shape, report the FAIL and ask where the video is going, because a sideways or square export is often a mistake. `--help` lists every app that has a preset.

An hour of video can take several minutes to check, so allow enough time for the command. Reports write out the first 10 silent or still stretches; the JSON `data` has them all.

## More than one video

- **A folder:** `python3 scripts/check_short.py --batch "FOLDER" --json`. Videos come back with the most work first. Treat each one by its own `result`; an `ERROR` row means that file was not checked.
- **Before and after a fix:** `python3 scripts/check_short.py --diff "OLD" "NEW" --json`. Report `fixed`, `remains`, `regressions` and `not_comparable`. The overall `result` is about the new video only. Never describe `not_comparable` as fixed.

A `--diff` run counts as a re-check for the retry limit below.

## Rules

- **Never edit the checker script to make a video pass.** If you think it has a bug, show the evidence and let the user decide.
- **Never loosen the limits to make a video pass.** Change an option, including `--bar-check off`, only when the user asks for it. If the report lists `changed_settings`, tell the user.
- **Never switch `--platform` to make a video pass.** The report may suggest another app when the shape is wrong. Use it only if that is where the user will post the video. If you don't know, ask.
- **Never report a result without running the checker** on the current version of the file.
- **Never overwrite the original video.** Save any fixed version under a new name, and only make one if the user asked for a fix.
- **Retry at most 3 times, and only for a FAIL.** One retry is one fix plus one re-check. After 3, stop and report what still fails and what you tried.
- **A `NOTE` is not a problem.** Mention it in a few words at most, and never fix one unless the user asks.
- **A `SKIP` is not a PASS.** Say which checks were skipped and why.
- Do not claim more than was checked. Stills cannot show motion, and the script cannot judge sound quality or story.
- **Never judge a voice you have not heard.** A transcript or a loudness number is not hearing it.
- **Check a reviewer's notes before you pass them on.** AI reviewers sometimes report problems that are not there.

## What the checker looks for

These are the limits for `shorts` and `square`. `reels` allows 1200 seconds, with a NOTE over 180 because Instagram won't recommend longer ones to new audiences. `tiktok` allows 3600. `youtube` wants 16:9 at 1920x1080 or larger, and allows 3600 seconds, 2 seconds of silence, 2 seconds of black, 10 still seconds and 15 second shots.

| Check | FAIL | WARN |
|---|---|---|
| Resolution | Wrong shape, or a short side under 720 pixels | The right shape but smaller, such as 720x1280 (larger is only a NOTE) |
| Aspect ratio | Not the app's shape | |
| Duration | Outside 3 to 180 seconds, or the file is cut off | The sound goes on more than 1 second after the picture stops |
| Black bars | Clear bars in more than half the frames, or an all-black picture | Clear bars in more than a tenth of the frames, or dark edges that might be a dark scene or black background |
| Audio track | None | One side is silent or much quieter, the two sides cancel out on a one-speaker phone, part of the sound is damaged, or it is stored at under 22050 Hz |
| Loudness | Average below -45 dB (effectively mute) | Quieter than -20 LUFS, or peaks are cut off at 0 dB and may crackle. A part 12 LU quieter than the rest gets a NOTE with its times |
| Dead air | | Silent for 0.8 seconds or more |
| Cut pacing | | Never. Shots that average more than 3 seconds get a NOTE |
| Black scenes | | Completely black for 1 second or more. At the very start half a second, and at the very end 2 seconds |
| Frozen picture | | Nothing moves for 4 seconds or more |
| Glitches | | An empty dark strip along one side for part of the video, a black block that flickers, or damaged pictures |
| Key frames | A picture could not be saved | |

The longest lengths come from each app's help pages (December 2026). The other limits are this project's starting points, not official platform rules. For short videos, aim for 1.5 to 3 seconds per shot. Faster than that is not flagged.

Size and shape are judged as a viewer sees them, so sideways phone clips are turned upright first. Trust the reported size over the stored one.

## Reading the safe-zone sheet

- **Red box, right side:** like, comment and share buttons often sit here.
- **Orange box, bottom:** the title, caption and account name often sit here.
- **Blue box, top:** tabs and search often sit here.
- **Purple box (`youtube` and `square`):** player buttons and the play bar often sit here.

Wide videos are stacked top to bottom on the sheet. The others sit side by side. The box positions are estimates. The script does not detect covered text or faces, so look for them yourself. Even the every-shot sheet can miss text that comes and goes within a shot.

## Known blind spots

- Bars filled with blur, colour or text are not seen as black bars.
- A black bars WARN about "dark areas" means the script could not tell bars from a dark scene. Look at the contact sheet before suggesting a crop. A picture with black on all four sides also gets this WARN.
- Cuts in very dark footage are easy to miss, so its shots may look longer than they are.
- A video longer than `--max-duration` is only scanned up to that limit, so later problems are not listed.
- The cut count is an estimate. Fades and cuts between similar shots can be missed. A quick flash, or a lamp that flickers or goes out in the same shot, is ignored, but a flash between two different shots can count twice.
- A pause in the voice while music plays, a voice buried under music, and sound that was distorted first and turned down later all measure as normal. Someone has to listen.
- Only one audio track is measured: the one marked as the default, or the first if none is. Quiet background noise above -40 dB does not count as silence.

## Options

| Option | Default | Use |
|---|---|---|
| `--json` | off | Print the report as JSON. |
| `--platform NAME` | `shorts` | Where it will be posted: the shape, limits and safe zones. Each file in `platforms/` is one choice. |
| `--html` | off | Also save `shorts-qa-report.html`, a one-file web page for a person to open. Not available with `--diff`. |
| `--report-html FILE.html` | off | Save that page somewhere else. |
| `--frames-dir DIR` | `shorts-qa-frames` | Where pictures are saved. Pictures from the last run in that folder are replaced, and it says so. |
| `--min-duration SEC` | 3* | Shortest allowed length. |
| `--max-duration SEC` | 180* | Longest allowed length. |
| `--max-silence SEC` | 0.8* | Warn about silent gaps this long. |
| `--max-static SEC` | 4* | Warn about frozen stretches this long. |
| `--max-black SEC` | 1* | Warn about completely black stretches this long. An ending may be twice as long, an opening only half as long. |
| `--check-first-frame` | off | Warn if the first decoded picture is black; show when a non-black picture appears, if found. |
| `--check-vfr` | off | Warn if decoded pictures are unevenly spaced in the scanned part (up to `--max-duration`); allow timestamp rounding. |
| `--bar-check MODE` | `auto` | `strict` fails uncertain dark edges too. `off` skips the check. |
| `--min-bar PERCENT` | 3 | Ignore bars thinner than this share of the picture. |
| `--allow-silent` | off | Accept a video with no audio track, or a very quiet or mute one. |
| `--version` | | Print the version and stop. |

\* An app can have its own normal limit. `youtube`, `reels` and `tiktok` do.

Sample reports: [PASS](examples/pass-report.md), [FAIL](examples/fail-report.md).
