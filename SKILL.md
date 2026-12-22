---
name: shorts-qa
description: "Checks a vertical short-form video (1080x1920, 9:16) on the local computer before any paid AI video review. Runs a fixed ffmpeg script for resolution, aspect ratio, duration, audio track and key frames, then reviews whether the story works with the sound off. Use when the user asks to check, QA, validate or review a YouTube Short, Reel, TikTok or other vertical video, asks 'is this short ready to post?', or is about to send one to an AI video model. Not for editing videos or for long landscape videos."
license: MIT
compatibility: Requires Python 3.9+ and ffmpeg (including ffprobe) on the PATH. No network access or API keys needed.
metadata:
  version: "0.1"
---

# Shorts QA

Run the free local check first. Only spend AI video-review tokens on a video that passes.

## Steps

1. Find the video file. If the user did not say which one, ask.
2. Run the checker. `scripts/` is inside this skill's folder, so use the full path to it if you are working somewhere else:

   ```bash
   python3 scripts/check_short.py "VIDEO" --frames-dir shorts-qa-frames
   ```

3. Read the exit code:

   | Code | Meaning | What to do |
   |---|---|---|
   | 0 | PASS | Go to step 4. |
   | 1 | FAIL | Stop. Report each `[FAIL]` line with a plain fix. Do not start an AI video review. |
   | 2 | Could not check | Show the error. This is not a PASS or a FAIL. If ffmpeg is missing, tell the user; do not install it without asking. |

4. After a PASS, read [references/muted-storytelling-checklist.md](references/muted-storytelling-checklist.md) and review the five saved frames against it.
5. Report the checker output word for word, then your checklist notes. Keep the two separate: the checker measures, the checklist is judgment.
6. Offer a paid AI video review only after steps 1-5, and only run it if the user says yes.

## Rules

- **Never edit the checker script to make a video pass.** If you think it has a bug, show the evidence and let the user decide.
- **Never loosen the limits to make a video pass.** Use `--allow-silent`, `--min-duration` or `--max-duration` only when the user asks for that limit.
- **Never report a PASS without running the checker** on the current version of the file.
- **Never overwrite the original video.** Save any fixed version under a new name, and only make one if the user asked for a fix.
- **Retry at most 3 times.** One retry is one fix plus one re-check. After 3, stop and report what still fails and what you tried.
- Do not claim more than was checked. Five frames cannot show pacing, motion or sound quality.

## Options

| Option | Default | Use |
|---|---|---|
| `--frames-dir DIR` | `shorts-qa-frames` | Where frames are saved. Frames from the last run in that folder are replaced. |
| `--min-duration SEC` | 3 | Shortest allowed length. |
| `--max-duration SEC` | 180 | Longest allowed length. |
| `--allow-silent` | off | Accept a video with no audio track. |

The duration defaults are this project's choice, not official platform rules. Check the platform's current limit when it matters.

Sample reports: [PASS](examples/pass-report.md), [FAIL](examples/fail-report.md).
