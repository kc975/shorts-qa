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

## Still open

- [x] Try it on real exported vertical video and adjust the limits (black endings, flashes, sound that outlasts the picture, slow pacing)
- [ ] Compare the safe-zone boxes with each app on a real phone
- [x] Run the evals with a real agent (6 of 6 in one full run, then the retry-limit scenario in one run)
- [x] See the GitHub Actions file run for the first time
- [ ] Run `skills-ref validate` (not installed)
- [x] Human review, then update the "pending" line in the README
- [ ] Decide when to make the GitHub repo public
- [ ] Fix a rare case: if the picture starts a few seconds after the sound, some file types can lose their later stills and FAIL
- [ ] v1.0.0 on PyPI: check that the name is free, remove the "Do Not Upload" line, add the project link, and make the README links work there
- [ ] When the repo goes public, make the `test` check required before merging to `main`. GitHub does not offer this for private repos on the free plan.

## Ideas for later

Not planned yet, only written down so they don't get lost.

- An MCP server, so AI apps that can't run scripts could use the checker
- Posting one video to several apps at once. This would need accounts and internet access, so it probably belongs in a separate project.
