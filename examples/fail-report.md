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
[PASS] Loudness: -18.9 LUFS, peak -13.5 dB
[WARN] Dead air: silent at 5.02s to 6.50s
       Fix: Trim the silent parts or fill them with sound.
[NOTE] Cut pacing: about 12.0s per shot, 0 cuts found (slow above 3s)
[PASS] Black scenes: no black stretch of 1s or more
[WARN] Frozen picture: nothing moves at 3.00s to 8.03s
       Fix: Add a cut, zoom or movement during the still parts.
[PASS] Glitches: no one-sided strip or flickering black block found
[PASS] Key frames: 5 stills and 1 safe-zone sheet saved
Not checked, so please look and listen yourself:
  - Whether YouTube Shorts covers any text or faces with its own buttons. Look inside the coloured boxes in shorts-qa-every-shot.jpg (4 pictures, from the only shot). Text that comes and goes between pictures isn't in it.
  - Whether the words are clear over the music, and whether the voice sounds natural. Listen to the whole video once.
RESULT: FAIL
```

**What to do next:** don't pay for an AI video review yet. Fix the FAIL first, look at each WARN, then run the checker again on the new version.
