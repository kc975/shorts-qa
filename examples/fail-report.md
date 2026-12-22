# Example: FAIL

This is real checker output for a made-up test-pattern video.

```text
shorts-qa report: sample-fail.mp4
[PASS] Resolution: 1080x1920 (need 1080x1920)
[PASS] Aspect ratio: 0.5625 (need 0.5625, which is 9:16)
[PASS] Duration: 12.00s (allowed 3s to 180s)
[FAIL] Black bars: top and bottom, covering 68% of the picture in 100% of frames
       Fix: Zoom or crop the picture until it fills the whole screen.
[PASS] Audio track: found
[PASS] Loudness: average -21.7 dB, peak -17.7 dB
[WARN] Dead air: silent at 5.02s to 6.50s
       Fix: Trim the silent parts or fill them with sound.
[WARN] Cut pacing: about 12.0s per shot, 0 cuts found (target 1.5s to 3s)
       Fix: Cut away sooner or add movement. If one long shot is on purpose, leave it.
[WARN] Frozen picture: nothing moves at 2.97s to 8.00s
       Fix: Add a cut, zoom or movement during the still parts.
[PASS] Key frames: 5 stills and 1 safe-zone sheet saved
RESULT: FAIL
```

**What to do next:** don't pay for an AI video review yet. Fix the FAIL first, look at each WARN, then run the checker again on the new version.
