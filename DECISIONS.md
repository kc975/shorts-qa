# Decisions

One line each: what was chosen, and why.

- **Subfolder named `shorts-qa`:** the skill standard needs the folder name to match the skill name.
- **Python with no add-ons:** easier to read and test than a shell script, with nothing extra to install.
- **Three results (PASS, FAIL, could not check):** a missing tool or broken file should never look like a bad video.
- **Length limit of 3 to 180 seconds:** a simple, adjustable default. (Changed in round 2: `reels` and `tiktok` now have the limits from their own help pages.)
- **No audio track is a FAIL:** it usually means an export mistake; `--allow-silent` covers silence on purpose.
- **Five frames (start, 25%, 50%, 75%, end):** enough to follow the story without a pile of pictures.
- **Sideways phone videos are judged as viewers see them:** otherwise good phone clips would fail.
- **`allowed-tools` left out:** pre-approving Python would let an assistant run far more than this checker.
- **Neutral Git name and email, for this repo only:** commits would otherwise contain a real name and email.
- **README said human review was "pending" until the maintainer tried real exported vertical video:** claiming it sooner would have been false.
- **No hook to block `git push`:** it was not requested as a file, and v0.1 stays tiny; `CLAUDE.md` says how to add real blocking.

## v0.2

- **WARN exits with 0, like PASS:** a warning may be a creative choice, so it should not block anything on its own.
- **Bars, mute sound and missing sound FAIL; gaps, distortion, black scenes and still shots WARN:** the first group is almost always a mistake, the second may be deliberate.
- **A bar must sit on two opposite sides and hold still:** this reduces false alarms from dark scenes, but a plain black background can still be flagged.
- **Silence means quieter than -40 dB:** real recordings have faint room noise, so waiting for perfect silence would miss gaps.
- **Audio that ends early counts as dead air:** the viewer hears silence either way.
- **A cut needs a score of 0.2 or more:** at 0.3, test cuts inside black bars were missed.
- **"Few cuts" and "nothing moves" are separate checks:** one long moving shot is not a frozen picture.
- **Shots that average more than 3 seconds are pointed out (a warning until v1.2, now a note):** the first version showed a 3-second target but only warned above 4, so a slow video could pass while missing the target on its own label. The rounded number on screen is the one that is judged. `--max-static` now only covers frozen pictures.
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
- **`--platform` only moves the boxes:** length limits and other checks stay the same, so results are easy to compare. (Changed in v1.2: see "Video shapes".)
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
- **Larger sizes such as 2160x3840 get a NOTE:** apps usually show less, but nothing is broken. It was a WARN until v1.2.
- **ffmpeg turns rotated clips upright, except for the older text-only `rotate` tag:** ffmpeg ignores that one, so the checker turns the picture itself. Some players ignore the tag too.
- **A sound track with nothing in it counts as no sound track:** viewers hear the same thing.
- **The default sound track is measured, not always the first one:** players start with the default, so a silent default must not hide behind a good first track.
- **A cut-off video is a FAIL, not an ERROR:** the first part was still measured. It needs two signs: ffmpeg reports damage, and the picture stops over half a second early. An MP4 or MOV that ends before the data it says it holds is enough by itself, because a file can lose its last frames without ffmpeg noticing. Counting frames was not used: a video trimmed on a phone can hide some, and that is normal.
- **ffmpeg runs inside the pictures folder and only sees plain file names:** ffmpeg 8 reads a folder name like `100%d` as "numbered pictures". ffmpeg 9 does not, so only the Linux test on GitHub showed it.
- **A video that holds its last picture uses that picture for its late stills:** there is no newer picture to save. The file must show that the picture really lasts to the end, because a cut-off file looks similar.

- **If a video ends in black, the end still shows the last clear picture before it:** a black still hides what to check, and the report says when it moved. A file that is cut off still fails, because the normal end still has to save first.
- **A flash is not a cut if the same picture comes back within 0.3 seconds:** the brightness must jump, the pictures around it must match, and the flash itself must be blank or still show the same shot. Without that last part, a quick cutaway to another shot was thrown away too. The limits came from one real Short, where the shots around a flash matched 94% or more, the flash itself 82% or more, and real cuts 68% or less, so they may need tuning.
- **A lamp that flickers or goes out is not a cut either:** the two pictures match 80% or more apart from their brightness, and the brightness jumps by 15 or more. The limits are starting points and may need tuning. Two similar shots with the same light still count as a cut.
- **One cut counts once:** when the new shot starts with a fast movement, ffmpeg also reports a jump on the picture after the cut. It is left out if that picture still looks like the first one of the new shot.
- **Silence after a cut-off file's last sound is not called dead air:** the rest of the file is missing, so "trim the silent parts" was wrong advice.
- **Sound that outlasts the picture gets its own note in the web report:** it used to be blamed on the length limit.

## Platform presets

- **One JSON file per app:** people can add an app without touching code, and Python reads JSON without add-ons.
- **A mistake in any preset stops the checker with a clear message:** a wrong box that nobody notices is worse.
- **The numbers are written twice, in the file and in the tests:** it catches typing slips and shows reviewers every change.
- **Every preset must say where its numbers came from:** guesses are allowed, but they have to be labelled.

## First run

- **The printed report path is the one you typed, never a full path:** it opens from where you are, and does not show private folder names. A full path you typed yourself is cut to the file name.
- **A missing ffmpeg error shows one install command for your computer:** a download page alone leaves people guessing. The same commands are in the README, and a test keeps them matching.

## Video shapes

- **A preset can set its own shape and limits:** a wide video could never pass before, and new shapes should not need new code.
- **Presets that set nothing keep the old behaviour exactly:** results for existing apps must not move by accident.
- **The longest lengths come from the apps' own help pages, read on December 24, 2026:** good 4-minute TikToks and Reels used to FAIL. TikTok says uploads can be 60 minutes. Instagram says 20 minutes, and that it won't recommend reels over 3 minutes to new audiences, so those get a NOTE. YouTube Shorts stay at 3 minutes.
- **`youtube` has looser limits:** a normal YouTube video has longer shots, pauses and still parts. With the vertical limits, almost every one would get warnings.
- **`youtube` stops at an hour:** that is the longest that was tried. A made-up 1080p video of that length took about 3 minutes and 640 MB of memory on one Mac. `--max-duration` raises the limit.
- **Reports list the first 10 silent or still stretches and count the rest:** a long video can have dozens. The JSON always has them all.
- **A size above 1920x1080 passes for `youtube` only:** YouTube's own help page recommends sizes up to 4K and beyond.
- **A wrong shape suggests other apps, but never switches by itself:** guessing the app from the shape would hide real export mistakes.
- **Wide frames are stacked on the sheet:** five side by side would be too small to read.

## Black scenes, quiet sound and notes

A private test of 30 clips found three misses: a black scene in the middle, a picture that ended before the sound, and very quiet sound. The limits below come from common practice, not from those clips.

- **A black scene of 1 second gets a WARN:** quick fades last about half a second, and some delivery checks only look for 2 seconds or more. Normal YouTube uses 2, and an ending may be twice as long, because fading out is normal.
- **A black opening only gets half that time:** people decide in the first moment whether to keep watching. Half a second leaves room for a normal fade-in.
- **A still part is timed until its last picture leaves the screen:** a video that ended on exactly 4 still seconds used to pass, because only the start of the last picture was counted.
- **Bars are measured on 60 pictures, not 2 a second:** with 16 pictures, bars in 52% of a short video were shown as 50% and only warned.
- **A black scene is not also called frozen:** one problem should give one message.
- **Quieter than -20 LUFS gets a WARN (it was -24 until round 2):** that is 6 dB under the common -14 target. At -24, a video at -23 passed even though it is clearly quieter than its neighbours. Below -24, the level US television aims for, it says "very quiet". `--allow-silent` accepts quiet sound too.
- **Loudness is shown in LUFS, not as an average in dB:** it is closer to how loud people hear it, and other tools use it. The JSON still has both.
- **One-channel sound is measured as if it plays on two speakers:** that is what phones do.
- **Sound may outlast the picture by 1 second:** a last note can ring out. More than that often means a missing scene.
- **NOTE is new, for things that are not problems:** slow cuts and extra-large sizes used to warn on videos with nothing wrong, and warnings that are often wrong get ignored. A NOTE never changes the result.
- **`--diff` calls a second frozen, silent or black part worse:** both versions had the same WARN, so it used to say "still there".
- **`--diff` still reports on the new video when the old one can't be read:** a damaged old copy is a common reason to export again.

## Short glitches

A video could pass every check while part of the picture was missing for a moment. These are easy to miss in an export and easy for a viewer to notice.

- **It only ever warns:** a strip or a blink can be on purpose, and the limits were set on a handful of videos.
- **A strip counts only if most of the video doesn't have it:** one that is always there is part of the design.
- **The picture next to a strip must stay brighter:** otherwise a wide title on a dark background looks like the edge of a strip.
- **Known limit:** a caption drawn across the edge of a strip can hide it, so check the copy without captions too if there is one.
- **A block counts only if the same picture is there before and after it:** otherwise it is a cut, a fade or something moving past.
- **It reuses the small copies of each frame that the checker already makes:** no extra pass over the video, so it adds almost no time.

## Frames folder

- **Pictures are made in a private temporary folder, then moved into place:** two checks at the same time in one folder used to delete each other's pictures, and a good video could FAIL.

## Taste review

- **It is a guide for the assistant, not a script:** the checker stays free, local and without AI, and people can use any model that can hear.
- **The reviewer must really hear the sound:** a transcript can't show that a line was said in a flat voice.
- **It asks for times and fixes, never scores:** two good models can rank the same videos in a very different order. Notes with exact times can be checked, and scores can't.
- **Every note is checked before the user sees it:** models can be wrong about things that are easy to measure, such as whether the music got quieter. Anything that can't be checked is labelled "heard only".
- **At most six problems, and none is a fine answer:** asking for a long list invites made-up ones.
- **It asks before a video leaves the computer:** the checker promises that nothing is sent, so this step must not break that quietly.
- **An earlier wording was scored on made-up clips:** two models each found all ten hidden faults in two broken clips, and reported no made-up faults on the two clean ones. Each model saw each clip once and the faults were obvious, so this shows the prompt works, not that it can judge taste.
- **The voice question asks about flat lines:** in that first test neither model mentioned that the voice was a plain computer one, so the question now asks about it directly. With the new question, both models picked out flat lines, but only one called the voice computer-made, so the guide also tells the user to listen.

## Older ffmpeg versions

- **Tests run on Ubuntu 22.04, 24.04 and the newest one:** they come with ffmpeg 4.4, 6.1 and 8.0. The new loudness check worked on ffmpeg 8 and 9 but stopped with an error on 4.4, and only testing there showed it.
- **Test clips are made in ways every version understands:** older versions lack some options for turned videos. One test is skipped on 4.4, because that version can't make its clip.

## Packaging

- **The scripts stay in `scripts/`:** Agent Skills expect them there. Only an installed copy gets a `shorts_qa` package folder.
- **Hatchling builds the package:** it can place single files, so the eval and skill-checking scripts are not installed. It is only used while building.
- **A "Do Not Upload" label stops a PyPI upload by accident:** PyPI refuses packages that carry it.
- **v1.0.0 is a GitHub release only:** the checks are ready to share, and PyPI can come later.

## Sound that plays but sounds wrong

Made-up clips showed that a dead left or right side, sides that cancel out, one quiet line and a damaged middle all passed.

- **Peaks at 0 dB only WARN if some of the sound sits flat there:** a loud, clean export often touches 0 dB for a few samples. Those used to be called distorted. The share comes from made-up clips: clean loud ones had 0.001% or less flat, and ones pushed 6 dB too far had 0.007% or more.
- **One side 15 dB quieter than the other is a WARN:** leaning a sound to one side by 6 dB is normal mixing.
- **Sides that lose 10 dB when added together are a WARN:** two unrelated sounds lose 3 dB, so 10 means they cancel out. Many phones and speakers play both sides as one.
- **A much quieter part is a NOTE, not a WARN:** a quiet line and a pause filled with soft music look the same to a meter, so it gives the times and lets a person listen.
- **Two damaged pieces are a WARN, one is not:** 83 made-up clips that were trimmed without re-encoding, some of them starting in the middle of a shot, had none. Small damage often gave only two. One could be a fluke in a camera or app that wasn't tried.
- **Not done, voice against music:** telling a voice from music needs an AI model. A number that only looks like an answer would be worse than none.
- **Not done, old distortion:** sound that was cut off and then turned down looks like loud, tightly mixed music. Every number tried either missed it or also flagged clean loud clips.

## What a PASS leaves out

- **One picture from every shot, not text detection:** finding text needs an extra package or an AI model. A caption that was only in one shot was invisible on five stills, and it shows up here. Long shots get a picture every 3 seconds, and 30 is the most, so a long video doesn't take minutes more.
- **Every report lists what was not checked:** people read PASS as "ready to post", but the checker can't see covered text or hear a bad voice.
- **A second run still replaces the first, but now says so:** a new folder for every run would fill people's disks and break the path in the guide.
- **Typing mistakes get two lines, not the full list of options:** the list hid the one line that mattered.
