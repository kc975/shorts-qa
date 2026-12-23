# Contributing

Thanks for helping! Small, focused changes are the easiest to review. New here? Pick a [good first issue](https://github.com/kc975/shorts-qa/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22): each one says what to change and when it is done.

## Before you start

- For anything bigger than a typo, open an issue first so we can agree on the idea.
- You need Python 3.9 or newer, plus `ffmpeg` and `ffprobe`. You don't need to install any Python packages.
- Name the folder `shorts-qa`. The skill check fails if it has another name.

## Make a change

1. Create a new branch.
2. Make one change, and add or update a test if the behaviour changed.
3. Run the checks below.
4. Open a pull request and fill in the short form.

## Add a platform preset

A preset tells the checker which parts of the picture an app covers with its own buttons and text. Adding one takes about 15 minutes, and the checker itself does not need to change.

1. **Measure.** Open a video in the app and take a screenshot. For each covered area, divide its position and size in pixels by the width or height of the video picture. For example, buttons that start 907 pixels across a 1080 pixel wide picture have `x` = 0.84.
2. **Add the file.** Copy `platforms/shorts.json` to `platforms/your-app.json` and put in your numbers. In `source`, name the phone, app version and date. If the app wants another video shape, start from `platforms/youtube.json` or `platforms/square.json` instead. The [preset guide](platforms/README.md) explains every field.
3. **Add the test.** Add one entry with the same numbers to `EXPECTED` in `tests/test_platforms.py`. If you set a size or limits, add them to `EXPECTED_SHAPES` too.
4. **Check it.** This takes about a second and says what to fix. GitHub runs the full set of tests for you:

   ```bash
   python3 -m unittest tests.test_platforms
   ```

5. **Look at it.** Run it on a video of your own in that shape, then open `shorts-qa-frames/shorts-qa-contact-sheet.png` and compare the boxes with your screenshot:

   ```bash
   python3 scripts/check_short.py my-video.mp4 --platform your-app
   ```

Then open a pull request. Say how you measured, but don't add screenshots that show private details.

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

GitHub runs the same three checks on every pull request, and also tries a `pip` install. None of them use AI or cost money.

## Ground rules

- **Never loosen a limit just to make a video pass.** If a limit is wrong, explain why and describe the video that showed it.
- **Never commit a video or private details.** Tests make their own clips. Keep names, emails, keys and home-folder paths out of files, screenshots and reports.
- **Keep it small.** Use only Python's standard library and ffmpeg.
- **Write in plain English.** Many people who use this are new to coding.
- **AI help is welcome.** Say so in your pull request, and check the result yourself first.

By contributing, you agree that your work is shared under this project's [MIT License](LICENSE).
