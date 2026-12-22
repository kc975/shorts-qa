# Contributing

Thanks for helping! Small, focused changes are the easiest to review.

## Before you start

- For anything bigger than a typo, open an issue first so we can agree on the idea.
- You need Python 3.9 or newer, plus `ffmpeg` and `ffprobe`. There are no Python packages to install.
- Name the folder `shorts-qa`. The skill check fails if it has another name.

## Make a change

1. Create a new branch.
2. Make one change, and add or update a test if the behaviour changed.
3. Run the checks below.
4. Open a pull request and fill in the short form.

## Run the checks

```bash
python3 scripts/validate_skill.py
```

```bash
python3 -m unittest discover -s tests -v
```

```bash
python3 scripts/run_evals.py --mode dry-run
```

GitHub runs the same three checks on every pull request. None of them use AI or cost money.

## Ground rules

- **Never loosen a limit just to make a video pass.** If a limit is wrong, explain why and describe the video that showed it.
- **Never commit a video or private details.** Tests make their own clips. Keep names, emails, keys and home-folder paths out of files, screenshots and reports.
- **Keep it small.** Use only Python's standard library and ffmpeg.
- **Write in plain English.** Many people who use this are new to coding.
- **AI help is welcome.** Say so in your pull request, and check the result yourself first.

By contributing, you agree that your work is shared under this project's [MIT License](LICENSE).
