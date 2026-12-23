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
RESULT: PASS
```

This is the safe-zone sheet it saved. "COVERED TEXT" sits in the orange area, where an app's title and caption usually go, so a viewer might not be able to read it.

![Five test-pattern frames with the commonly covered areas tinted](demo-contact-sheet.png)

**What to do next:** look at the sheet and go through the muted-first checklist. The script marks the covered areas, but it can't tell whether text or faces are inside them. That is why this video still gets a PASS.
