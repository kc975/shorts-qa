# Example: FAIL

This is real checker output for a made-up test-pattern video.

```text
shorts-qa report: sample-fail.mp4
[FAIL] Resolution: 1280x720 (need 1080x1920)
[FAIL] Aspect ratio: 1.7778 (need 0.5625, which is 9:16)
[FAIL] Duration: 2.00s (allowed 3s to 180s)
[FAIL] Audio track: no audio track
[PASS] Key frames: 5 saved
RESULT: FAIL
```

**What to do next:** stop here and don't pay for an AI video review yet. Re-export the video as 1080x1920, make it at least 3 seconds long, and add an audio track (or use `--allow-silent` if the silence is on purpose). Then run the checker again.
