# Example: PASS

This is real checker output for a made-up test-pattern video.

```text
shorts-qa report: sample-pass.mp4
[PASS] Resolution: 1080x1920 (need 1080x1920)
[PASS] Aspect ratio: 0.5625 (need 0.5625, which is 9:16)
[PASS] Duration: 10.00s (allowed 3s to 180s)
[PASS] Black bars: no steady black bars found
[PASS] Audio track: found
[PASS] Loudness: -14.8 LUFS, peak -9.0 dB
[PASS] Dead air: no silent gap of 0.8s or more
[PASS] Cut pacing: about 2.0s per shot, 4 cuts found (slow above 3s)
[PASS] Black scenes: no black stretch of 1s or more
[PASS] Frozen picture: no still stretch of 4s or more
[PASS] Glitches: no one-sided strip or flickering black block found
[PASS] Key frames: 5 stills and 1 safe-zone sheet saved
Not checked, so please look and listen yourself:
  - Whether YouTube Shorts covers any text or faces with its own buttons. Look inside the coloured boxes in shorts-qa-every-shot.jpg (5 pictures, from all 5 shots it found). Text that comes and goes between pictures isn't in it.
  - Whether the words are clear over the music, and whether the voice sounds natural. Listen to the whole video once.
RESULT: PASS
```

This is the every-shot sheet it saved. "COVERED TEXT" sits in the orange area, where an app's title and caption usually go, so a viewer might not be able to read it.

![One test-pattern picture from each of the 5 shots, with the commonly covered areas tinted](demo-every-shot.jpg)

**What to do next:** look at the sheet and go through the muted-first checklist. The script marks the covered areas, but it can't tell whether text or faces are inside them. That is why this video still gets a PASS.
