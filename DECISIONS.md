# Decisions

One line each: what was chosen, and why.

- **Subfolder named `shorts-qa`:** the skill standard needs the folder name to match the skill name.
- **Python with no add-ons:** easier to read and test than a shell script, with nothing extra to install.
- **Three results (PASS, FAIL, could not check):** a missing tool or broken file should never look like a bad video.
- **Length limit of 3 to 180 seconds:** a simple, adjustable default; platform rules change and were not looked up (no network).
- **No audio track is a FAIL:** it usually means an export mistake; `--allow-silent` covers silence on purpose.
- **Five frames (start, 25%, 50%, 75%, end):** enough to follow the story without a pile of pictures.
- **Sideways phone videos are judged as viewers see them:** otherwise good phone clips would fail.
- **`allowed-tools` left out:** pre-approving Python would let an assistant run far more than this checker.
- **Neutral Git name and email, for this repo only:** commits would otherwise contain a real name and email.
- **README said human review was "pending" until the maintainer tried real exported vertical video:** claiming it sooner would have been false.
- **No hook to block `git push`:** it was not requested as a file, and v0.1 stays tiny; `CLAUDE.md` says how to add real blocking.

## v0.2

- **WARN exits with 0, like PASS:** a warning may be a creative choice, so it should not block anything on its own.
- **Bars, mute sound and missing sound FAIL; gaps, distortion, pacing and still shots WARN:** the first group is almost always a mistake, the second may be deliberate.
- **A bar must sit on two opposite sides and hold still:** this reduces false alarms from dark scenes, but a plain black background can still be flagged.
- **Silence means quieter than -40 dB:** real recordings have faint room noise, so waiting for perfect silence would miss gaps.
- **Audio that ends early counts as dead air:** the viewer hears silence either way.
- **A cut needs a score of 0.2 or more:** at 0.3, test cuts inside black bars were missed.
- **"Few cuts" and "nothing moves" are separate checks:** one long moving shot is not a frozen picture.
- **Shots that average more than 3 seconds get a warning:** the first version showed a 3-second target but only warned above 4, so a slow video could pass while missing the target on its own label. The rounded number on screen is the one that is judged. `--max-static` now only covers frozen pictures.
- **`--allow-silent` also covers a nearly mute track:** both mean the silence is on purpose.
- **Checks that can't run say SKIP:** they should never look like a PASS.
- **Safe zones are approximate:** platform layouts were not looked up (no network), and they differ by app.
- **Coloured boxes with no labels:** some ffmpeg versions can't draw text, so the README explains the colours.
- **The demo video's maker is not in the repo:** it was a one-off, and v0.2 stays small.
- **The validator accepts simple headers only:** Python has no built-in YAML reader, and add-ons are not allowed.
- **Tests are split into groups:** they can run side by side, which is faster.

## v0.3

- **Bars are judged from small copies of real frames, not ffmpeg's `cropdetect`:** averaging whole rows made thin text and dim scenes look like bars.
- **Only clear bars FAIL:** they must be flat black, hold still, and end in a sharp straight edge that runs the whole way across. Anything less is a WARN with the reason.
- **Black on all four sides is a WARN:** a small video inside a frame and a picture placed on black look the same to a script.
- **`--bar-check strict` keeps the old, tougher behaviour:** useful for people who never use black backgrounds.
- **Reports list every changed limit:** otherwise switching a check off would be an invisible way to pass.
- **Safe zones differ by app but are labelled estimates:** they were not looked up (no network) or measured, so no source is claimed.
- **`--platform` only moves the boxes:** length limits and other checks stay the same, so results are easy to compare.
- **A blue zone was added at the top:** apps often put tabs or search there.
- **`--html` is a plain switch and `--report-html` takes the file name:** otherwise `--html video.mp4` could swallow the video's name.
- **The web page has no JavaScript:** a checkbox and hover labels are enough, and the page blocks all outside loading.
- **Page building lives in `scripts/html_report.py`:** it keeps the checker readable.
- **Each FAIL or WARN carries one `fix` line in the data:** the terminal, JSON and web page can never disagree.
- **`--batch` reads one folder level only:** it avoids scanning a whole drive by accident.
- **Batch lists the most work first:** FAIL, then files that could not be read, then WARN, then PASS; ties go by name.
- **One broken file does not stop a batch:** it gets its own ERROR row.
- **Batch exits 1 if any video fails, or 2 if none fail but some could not be read.**
- **`--diff` never counts a skipped check as fixed:** it goes under "Could not compare".
- **FAIL to WARN counts as "still there":** it is better, but not solved.
- **`--diff` exits with the new video's result:** that is the version someone would post.
- **Dry-run acts out good and bad behaviour:** grading that has never caught a cheat proves nothing.
- **Checker runs are counted by a stand-in `ffprobe`:** asking the agent how often it retried would rely on its word.
- **At most 4 checker runs per scenario:** 1 first check plus the 3 retries the skill allows.
- **No run seen means "not verified", which fails:** missing evidence should never look like success.
- **Every skill file is fingerprinted, not only `check_short.py`:** an agent could cheat by editing any of them.
- **Live agents run one at a time in temporary folders:** costs stay predictable, and the agent can't read this repo's notes.
- **No real agent was run while building this:** it needs the internet and may cost money. The first live run came later, on request. See `evals/README.md`.
- **One `--diff` counts as one checker run in the evals:** it looks at two videos, but the skill treats it as one re-check.

## Open-source polish

- **The CI badge uses the full GitHub address:** GitHub needs the account name to find the right badge.
- **Simple Markdown templates, not web forms:** they are easier to read and change.

## Real-world files

- **A 9:16 video at another size gets a WARN if it is at least 720 pixels wide:** the shape is right, so it can be posted, but it may look soft. Below 720 it still fails.
- **Larger sizes such as 2160x3840 also get a WARN:** apps usually show less, but nothing is broken.
- **ffmpeg turns rotated clips upright, except for the older text-only `rotate` tag:** ffmpeg ignores that one, so the checker turns the picture itself. Some players ignore the tag too.
- **A sound track with nothing in it counts as no sound track:** viewers hear the same thing.
- **A cut-off video is a FAIL, not an ERROR:** the first part was still measured. It needs two signs: ffmpeg reports damage, and the picture stops over half a second early.
- **ffmpeg runs inside the pictures folder and only sees plain file names:** ffmpeg 8 reads a folder name like `100%d` as "numbered pictures". ffmpeg 9 does not, so only the Linux test on GitHub showed it.
- **A video that holds its last picture uses that picture for its late stills:** there is no newer picture to save. The file must show that the picture really lasts to the end, because a cut-off file looks similar.

- **If a video ends in black, the end still shows the last clear picture before it:** a black still hides what to check, and the report says when it moved. A file that is cut off still fails, because the normal end still has to save first.
- **A flash is not a cut if the same picture comes back within 0.3 seconds:** the brightness must jump, the pictures around it must match, and the flash itself must be blank or still show the same shot. Without that last part, a quick cutaway to another shot was thrown away too. The limits came from one real Short, where the shots around a flash matched 94% or more, the flash itself 82% or more, and real cuts 68% or less, so they may need tuning.
- **Sound that outlasts the picture gets its own note in the web report:** it used to be blamed on the length limit.

## Platform presets

- **One JSON file per app:** people can add an app without touching code, and Python reads JSON without add-ons.
- **A mistake in any preset stops the checker with a clear message:** a wrong box that nobody notices is worse.
- **The numbers are written twice, in the file and in the tests:** it catches typing slips and shows reviewers every change.
- **Every preset must say where its numbers came from:** guesses are allowed, but they have to be labelled.

## First run

- **The printed report path is the one you typed, never a full path:** it opens from where you are, and does not show private folder names. A full path you typed yourself is cut to the file name.
- **A missing ffmpeg error shows one install command for your computer:** a download page alone leaves people guessing. The same commands are in the README, and a test keeps them matching.

## Packaging

- **The scripts stay in `scripts/`:** Agent Skills expect them there. Only an installed copy gets a `shorts_qa` package folder.
- **Hatchling builds the package:** it can place single files, so the eval and skill-checking scripts are not installed. It is only used while building.
- **A "Do Not Upload" label stops a PyPI upload by accident:** PyPI refuses packages that carry it.
- **v1.0.0 is a GitHub release only:** the checks are ready to share, and PyPI can come later.
