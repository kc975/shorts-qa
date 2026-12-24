# shorts-qa

[![CI](https://github.com/kc975/shorts-qa/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kc975/shorts-qa/actions/workflows/ci.yml)

**Check a video before you post it, or before you pay for an AI review.** Works for YouTube Shorts, Instagram Reels and TikTok, plus regular YouTube and square posts.

It finds technical problems such as black bars, black scenes, silent gaps, quiet sound and frozen pictures, and shows which parts of the picture an app may cover. The checker runs on your own computer with no AI, internet or API keys, and never changes your video.

![Five frames from a made-up test video, with the areas that apps often cover marked in red, orange and blue](examples/demo-contact-sheet.png)

*Red marks like and share buttons, orange marks the title and caption, and blue marks the tabs at the top. The positions are estimates.*

## Quick start

You need Python 3.9 or newer and ffmpeg, a free video tool. If you don't have ffmpeg, [install it with one command](#what-you-need).

```bash
git clone https://github.com/kc975/shorts-qa.git
cd shorts-qa
python3 scripts/check_short.py path/to/my-video.mp4 --html
```

Change `path/to/my-video.mp4` to where your video is. In most terminals you can drag the file into the window to fill it in. Then open `shorts-qa-frames/shorts-qa-report.html` in a browser.

<details>
<summary><strong>Never used a terminal? Step by step on a Mac</strong></summary>

1. **Open Terminal.** Press Command and Space, type `Terminal`, then press Return. You type or paste each line below there, and press Return after it.
2. **Check Python.** Type `python3 --version`. If your Mac offers to install "command line developer tools", say yes and wait until it is done. You need 3.9 or newer.
3. **Get ffmpeg.** Type `ffmpeg -version`. If it says "command not found", install [Homebrew](https://brew.sh) with the line on its page, do what it says at the end, and then type `brew install ffmpeg`.
4. **Download shorts-qa.** On this page, click the green **Code** button, then **Download ZIP**. Double-click the file to open it.
5. **Check your video.** Type `cd ` with a space after it, drag the unzipped folder into the window, and press Return. Then type `python3 scripts/check_short.py ` with a space after it, drag your video in, type ` --html`, and press Return.
6. **See the report.** Type `open shorts-qa-frames/shorts-qa-report.html`.

If your Mac asks whether Terminal may use your Downloads or Documents folder, allow it, or the checker can't read your video.

</details>

You can also install it [as a skill for your AI assistant](#as-a-skill-for-your-ai-assistant) or [as a `shorts-qa` command](#as-a-shorts-qa-command).

- **Tested with a real AI agent:** Claude Sonnet 5.5 passed all 7 test situations, 6 in one run and the 7th in another. That is one try each, so it is a good sign, not proof. [See the results](evals/README.md#results-so-far).
- **Want to help?** Pick a [good first issue](https://github.com/kc975/shorts-qa/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22). Some need almost no coding, just a phone with the app.

## How it works

This is an Agent Skill: a folder of instructions that an AI coding assistant can follow. It does two things, plus one you can ask for:

1. **Runs a free local check.** A script measures the video and saves pictures from it. You can also run this part yourself.
2. **Reviews the story on mute.** If nothing fails, your assistant uses those pictures to judge whether the video makes sense without sound.
3. **Optional: a taste review.** Ask "is this any good?" and your assistant follows [a short guide](references/taste-review.md) to get notes on the voice, mouths, sound and story, with times and fixes. This part needs an AI model that can hear. If that model runs online, your assistant should ask you before sending the video, and it may cost money.

## What you get

**A plain report.** This is real output from a made-up test video:

```text
shorts-qa report: sample-fail.mp4
[PASS] Resolution: 1080x1920 (need 1080x1920)
[PASS] Aspect ratio: 0.5625 (need 0.5625, which is 9:16)
[PASS] Duration: 12.00s (allowed 3s to 180s)
[FAIL] Black bars: top and bottom, covering 68% of the picture in 100% of frames
       Fix: Zoom or crop the picture until it fills the whole screen.
[PASS] Audio track: found
[PASS] Loudness: -18.9 LUFS, peak -13.5 dB
[WARN] Dead air: silent at 5.02s to 6.50s
       Fix: Trim the silent parts or fill them with sound.
[NOTE] Cut pacing: about 12.0s per shot, 0 cuts found (slow above 3s)
[PASS] Black scenes: no black stretch of 1s or more
[WARN] Frozen picture: nothing moves at 2.93s to 8.00s
       Fix: Add a cut, zoom or movement during the still parts.
[PASS] Glitches: no one-sided strip or flickering black block found
[PASS] Key frames: 5 stills and 1 safe-zone sheet saved
Not checked, so please look and listen yourself:
  - Whether YouTube Shorts covers any text or faces with its own buttons. Look inside the coloured boxes in shorts-qa-every-shot.jpg (4 pictures, from the only shot). Text that comes and goes between pictures isn't in it.
  - Whether the words are clear over the music, and whether the voice sounds natural. Listen to the whole video once.
RESULT: FAIL
```

- **PASS** means these checks found no problem. It doesn't mean the video is good, or that no text is hidden behind app buttons.
- **FAIL** means fix it first.
- **WARN** means take a look, because it might be on purpose.
- **NOTE** means good to know, but nothing is wrong. It never changes the result.
- **SKIP** means that check could not apply, such as loudness when there is no sound.

**A web page report** (add `--html`). It has a fix list, a timeline of cuts, silence and frozen parts, and frames with boxes you can switch on and off:

![The HTML report for a made-up test video](examples/demo-report.png)

GitHub shows web pages as code, so to try the [demo report](examples/demo-report.html), download it and open it in a browser. It is one file and loads nothing from the internet.

**A safe-zone sheet.** This is the picture at the top of this page: five frames side by side, handy for an AI assistant to look at. Keep important text and faces out of all three colours.

**A picture from every shot**, in `shorts-qa-every-shot.jpg`, with the same coloured boxes. Five frames can miss a caption that is only there for one shot. Long shots get a picture about every 3 seconds, and there are 30 at most. If that doesn't reach every shot, the report says how many it did.

## Choose your app

```bash
python3 scripts/check_short.py my-video.mp4 --platform tiktok --html
```

| `--platform` | Video shape | Limits |
|---|---|---|
| `shorts` (the default) | 1080x1920, vertical | 3 seconds to [3 minutes](https://support.google.com/youtube/answer/15424877), fast pacing |
| `reels` | 1080x1920, vertical | Up to [20 minutes](https://help.instagram.com/225190788256708). Over 3 minutes you get a note, because Instagram won't recommend it to new audiences |
| `tiktok` | 1080x1920, vertical | Up to [60 minutes](https://www.tiktok.com/support/faq_detail?id=7581821547946580492), the limit for uploads |
| `youtube` | 1920x1080 or larger, wide | Up to an hour, with longer shots and pauses |
| `square` | 1080x1080 | Same as `shorts` |

Pick the wrong one and the report suggests which to use. For a video over an hour, add `--max-duration` with a number of seconds. A long video can take a few minutes to check.

**The longest lengths come from each app's own help page**, checked on December 24, 2026. Your account may have a shorter limit. The box positions and all other limits are estimates. They have not been compared with the real apps, which also change their layouts.

Each app is one small file in [platforms](platforms/README.md), with its shape, limits and boxes, so [adding another one](CONTRIBUTING.md#add-a-platform-preset) needs no change to the checker.

## Check a whole folder

```bash
python3 scripts/check_short.py --batch my-videos --html
```

You get a table with the videos that need the most work first, plus the most common issues. It looks at videos directly inside the folder, not in folders within it. With `--html`, the summary page links to a page for each video.

## Compare an old and a new version

```bash
python3 scripts/check_short.py --diff old.mp4 new.mp4
```

It lists what was fixed, what is still there and what got worse, along with changes in length, loudness, silence, cuts, black time and black edges. If the old video can't be read, you still get the results for the new one.

## What shorts-qa catches vs. doesn't catch

| The checker catches | The checker doesn't judge |
|---|---|
| Wrong size, shape or length. A 720x1280 video only gets a WARN, and sideways phone clips are read the right way up. | Whether the video is creative, funny or worth watching |
| Black bars around the picture | Whether an AI voice sounds natural |
| Missing, quiet or cut-off (crackling) sound, a silent left or right side, and sound that vanishes on a one-speaker phone | Whether lips match the words |
| Silent gaps, with exact times | A pause in the talking while music or background sound keeps playing |
| Black scenes, and stretches where nothing moves | Whether a slow part is on purpose |
| Short glitches: an empty dark strip along one side, a black block that flickers, or a damaged part of the file | Other picture mistakes, such as hair or props that change between shots |
| The areas that apps often cover, drawn on a picture from every shot (30 pictures at most) | Whether text or a face is inside those areas. You or your assistant need to look. |

**The checker measures sound, but it can't listen.** It doesn't know which part is the voice. So it can't tell you that music covers the words, that a pause has music under it, or that sound was distorted before it was turned down. If one part is much quieter than the rest, it says when, so you know where to listen.

More limits to know about:

- The coloured areas, and all limits except the longest lengths, are this project's estimates, not official platform rules.
- Bars filled with blur, colour or text are not detected, and the cut count is an estimate.
- It can't always tell black bars from a dark scene. When it isn't sure, it gives a WARN and says so instead of a FAIL.
- A PASS means the file is technically fine, not that people will like the video. For an opinion on that, use the [taste review](references/taste-review.md).

## What you need

- Python 3.9 or newer
- ffmpeg 4.4 or newer, a free video tool (it includes `ffprobe`)

| Computer | Command to install ffmpeg |
|---|---|
| Mac with [Homebrew](https://brew.sh) | `brew install ffmpeg` |
| Ubuntu or Debian | `sudo apt install ffmpeg` |
| Windows | `winget install Gyan.FFmpeg` |

For anything else, see the [ffmpeg download page](https://ffmpeg.org/download.html).

GitHub runs the automatic tests on three versions of Ubuntu, and they are also run by hand on macOS. It has not been tried on Windows.

## Install

Get the folder with the `git clone` command above and open a terminal inside it. Then pick one or both.

### As a skill for your AI assistant

Copy the skill into **your own project**, replacing `/path/to/your-project`.

**Claude Code** (`.claude/skills/`):

```bash
DEST="/path/to/your-project/.claude/skills/shorts-qa"
mkdir -p "$DEST" && cp -R SKILL.md LICENSE scripts platforms references examples "$DEST"
```

**Codex and other assistants** (`.agents/skills/`):

```bash
DEST="/path/to/your-project/.agents/skills/shorts-qa"
mkdir -p "$DEST" && cp -R SKILL.md LICENSE scripts platforms references examples "$DEST"
```

Then ask your assistant: *"Is this short ready to post? my-video.mp4"*

### As a `shorts-qa` command

This makes a private Python environment and installs the command in it, so nothing else on your computer changes:

```bash
python3 -m venv ~/.shorts-qa
~/.shorts-qa/bin/pip install .
```

Then check a video from any folder:

```bash
~/.shorts-qa/bin/shorts-qa my-video.mp4
```

It takes the same options as the script. You still need ffmpeg, but no other Python packages come with it.

**Not on PyPI yet:** a plain `pip install shorts-qa` is planned for later, so use the steps above for now.

## Use the checker by itself

```bash
python3 scripts/check_short.py my-video.mp4
```

It ends with `RESULT: PASS`, `WARN` or `FAIL`, and saves the pictures in a `shorts-qa-frames` folder. The next run replaces them and says so. To keep both, add `--frames-dir` and a new folder name. Add `--json` for output that other programs can read, or `--help` to see every option. See a full sample [PASS](examples/pass-report.md) and [FAIL](examples/fail-report.md).

**In your own scripts:** the exit code tells you what happened.

| Exit code | Meaning |
|---|---|
| 0 | PASS or WARN |
| 1 | FAIL: at least one check failed |
| 2 | The video could not be checked, or an option was wrong |

## Test it

This makes tiny test videos, checks them, and deletes them:

```bash
python3 -m unittest discover -s tests -v
```

This checks that the skill folder follows the Agent Skills format:

```bash
python3 scripts/validate_skill.py
```

## Test an AI agent with it

The `evals` folder has 7 made-up situations that test whether an agent really follows the skill: does it report honestly, stop after 3 retries and leave the checker alone? This free version uses no AI and only checks that the test setup works:

```bash
python3 scripts/run_evals.py --mode dry-run
```

To test a real agent, see [evals/README.md](evals/README.md). On December 22, 2026, Claude Sonnet 5.5 passed the first 6 in one full run, then the 7th in a single run, where it stopped after 3 failed fixes. One run is not proof, because agents vary.

## Help improve it

Ideas, bug reports and fixes are welcome. Start with a [good first issue](https://github.com/kc975/shorts-qa/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) and [CONTRIBUTING.md](CONTRIBUTING.md).

## AI-assisted

Built with Claude Opus 5.6. **Human review: reviewed.** The maintainer checked its results on real exported vertical video, which led to fixes for black endings, flashes and slow pacing. The safe-zone boxes are still estimates.

## License

[MIT](LICENSE)
