# Example: FAIL

This is real checker output for a made-up test-pattern video.

```text
shorts-qa report: sample-fail.mp4
[PASS] Resolution: 1080x1920 (need 1080x1920)
[PASS] Aspect ratio: 0.5625 (need 0.5625, which is 9:16)
[PASS] Duration: 12.00s (allowed 3s to 180s)
[FAIL] Black bars: top and bottom, covering 68% of the picture in 100% of frames
[PASS] Audio track: found
[PASS] Loudness: average -21.7 dB, peak -17.7 dB
[WARN] Dead air: silent at 5.02s to 6.50s
[WARN] Cut pacing: about 12.0s per shot, 0 cuts found (target 1.5s to 3s)
[WARN] Frozen picture: nothing moves at 2.97s to 8.00s
[PASS] Key frames: 5 stills and 1 safe-zone sheet saved
RESULT: FAIL
```

**What to do next:** don't pay for an AI video review yet.

1. **Must fix:** zoom or crop the picture until it fills the whole screen, with no black bars.
2. **Worth a look:** fill or trim the silent gap from 5.02s to 6.50s, and add movement or a cut between 2.97s and 8.00s.
3. Run the checker again on the new version.
