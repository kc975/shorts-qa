# shorts-qa

A small Agent Skill that checks vertical short videos on your own computer **before** you spend money on AI video review.

An Agent Skill is a folder of instructions that an AI coding assistant can follow. This one does two things:

1. **Runs a free local check.** A script looks at the video's size, shape, length and audio track, then saves five still pictures from it.
2. **Reviews the story on mute.** If the check passes, your assistant uses those pictures to judge whether the video makes sense without sound.

The script uses no AI, internet or API keys, and it never changes your video.

## What you need

- Python 3.9 or newer
- [ffmpeg](https://ffmpeg.org/download.html), a free video tool (it includes `ffprobe`)

Tested on macOS only so far.

## Install

Download this folder and open a terminal inside it. Then copy the skill into **your own project**, replacing `/path/to/your-project`.

**Claude Code** (`.claude/skills/`):

```bash
DEST="/path/to/your-project/.claude/skills/shorts-qa"
mkdir -p "$DEST" && cp -R SKILL.md LICENSE scripts references examples "$DEST"
```

**Codex and other assistants** (`.agents/skills/`):

```bash
DEST="/path/to/your-project/.agents/skills/shorts-qa"
mkdir -p "$DEST" && cp -R SKILL.md LICENSE scripts references examples "$DEST"
```

Then ask your assistant: *"Is this short ready to post? my-video.mp4"*

## Use the checker by itself

```bash
python3 scripts/check_short.py my-video.mp4
```

It ends with `RESULT: PASS` or `RESULT: FAIL`. See a sample [PASS](examples/pass-report.md) and [FAIL](examples/fail-report.md). Add `--help` to see the options.

## Test it

This makes tiny test videos, checks them, and deletes them:

```bash
python3 -m unittest discover -s tests -v
```

## What it can't tell you

- "Audio track found" means a track exists. It could still be silent.
- The 3 to 180 second limit is this project's default, not an official platform rule.
- A PASS means the file is technically fine, not that people will like the video.

## AI-assisted

Built with Claude Opus 5.6. **Human review: pending for v0.1.**

## License

[MIT](LICENSE)
