# Plan

What was built in each version, as written at the time, is in [docs/history](docs/history).

## v0.1

- [x] Checker, tests, skill instructions, checklist, examples, README and license

## v0.2

- [x] Check for black bars, dead air, loudness, cut pacing and frozen shots
- [x] Make the safe-zone sheet
- [x] Add `--json` and the WARN status
- [x] Add the skill validator
- [x] Add tests for every new check
- [x] Add the GitHub Actions file
- [x] Update the skill, checklist, README, examples and demo picture

## v0.3

- [x] Milestone 1: tell black bars from dark scenes
- [x] Milestone 2: platform presets and HTML report
- [x] Milestone 3: batch and before/after modes
- [x] Milestone 4: skill evals, docs and CI

## Real-world files

- [x] Rotated phone clips, with upright pictures
- [x] A WARN for 9:16 videos in other sizes
- [x] Odd file names
- [x] Clear errors for damaged, empty and wrong files

## Open-source ready

- [x] One JSON file per app in `platforms/`, checked automatically
- [x] `pip install .` gives a `shorts-qa` command

## v1.2: other video shapes

- [x] Presets can set their own shape and limits
- [x] `youtube` (wide) and `square` presets
- [x] Suggest the right app when the shape is wrong
- [x] Black scenes, very quiet sound, and sound with no picture
- [x] Notes for things that are not problems

## v1.2: short glitches

- [x] Warn about a one-sided dark strip or a flickering black block
- [x] Stop two checks in one folder from failing a good video

## v1.2: taste review

- [x] A guide for an optional review by a model that can hear
- [x] Score it on made-up clips with known faults (two models, 10 of 10 each, one run per clip, before the voice question changed)
- [ ] Score it again on harder clips, where the faults are small

## Still open

- [x] Try it on real exported vertical video and adjust the limits (black endings, flashes, sound that outlasts the picture, slow pacing)
- [ ] Compare the safe-zone boxes with each app on a real phone
- [x] Run the evals with a real agent (6 of 6 in one full run, then the retry-limit scenario in one run)
- [x] See the GitHub Actions file run for the first time
- [ ] Run `skills-ref validate` (not installed)
- [x] Human review, then update the "pending" line in the README
- [x] Make the GitHub repo public
- [ ] Fix a rare case: if the picture starts a few seconds after the sound, some file types can lose some of their stills and FAIL
- [ ] Put it on PyPI: check that the name is free, remove the "Do Not Upload" line, add the project link, and make the README links work there
- [x] Make the `test` check required before merging to `main`

## Ideas for later

Not planned yet, only written down so they don't get lost.

- An MCP server, so AI apps that can't run scripts could use the checker
- Posting one video to several apps at once. This would need accounts and internet access, so it probably belongs in a separate project.
