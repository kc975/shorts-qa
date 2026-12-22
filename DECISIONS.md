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
- **README says human review is "pending":** nobody has reviewed it yet, so claiming otherwise would be false.
- **No hook to block `git push`:** it was not requested as a file, and v0.1 stays tiny; `CLAUDE.md` says how to add real blocking.
