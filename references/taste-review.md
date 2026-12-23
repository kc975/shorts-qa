# Taste review

The checker finds broken files. This finds videos that work but feel off: a flat voice, a picture that doesn't match the words, a story nobody can follow.

Use it when the checker did not FAIL and the user wants to know if the video is any **good**. It needs an AI model that can **hear** sound and **see** pictures. It is optional, it is an opinion, and it never changes the checker's result.

## 1. Make sure the reviewer can hear

- Never judge a voice from a transcript, captions or loudness numbers. They can't show whether a line is acted well.
- A PASS on Loudness only means it is loud enough. It says nothing about how it sounds.
- If you can't hear the file, say so and offer to hand the video to a model that can.
- If there is no such model, or no yes yet, do only the picture part: look at 2 frames a second, answer questions 1, 2, 7 and 8 below, and say that the sound was not reviewed.

## 2. Ask before the video leaves this computer

Say which file, which service and what it might cost, then wait for a yes. If no service is set up, ask the user which one they use. A yes covers those files and that service only. Skip this if the review runs on this computer.

## 3. Make a small copy

It keeps the full sound and gives nothing away in its name:

```bash
ffmpeg -y -i "VIDEO" -vf "scale=720:720:force_original_aspect_ratio=increase:force_divisible_by=2" -c:v libx264 -crf 23 -pix_fmt yuv420p -c:a aac -b:a 192k film-1.mp4
```

## 4. Send this prompt

Fill in the first line. If you don't know who the video is for, write "a general audience". Keep only the last block that fits: story, or tutorial, demo and ad. Don't tell the reviewer your own opinion, the user's opinion or what you hope to hear.

```text
Please review film-1.mp4. It is a [story / tutorial / product demo / ad] for [who it is for].

This is a blind review. Judge only the file, and don't open notes, scripts or past chats about it.
Listen to the sound directly. If you can't hear it, say so and stop. Don't guess from a transcript.
If you see still frames instead of moving video, take at least 2 a second, and 8 a second while someone speaks on screen.

Start with one sentence that says what happens and why. If you can't, say where you got lost.

Then look for problems with these. Skip any that don't apply:
1. Start: is it clear within 6 seconds what this is and why to keep watching?
2. Match: does the picture show what the voice says, when it says it? Is anything promised but never shown?
3. Mood: do the light, place, music and faces fit the moment? A scary line in bright daylight does not.
4. Voice: does each voice sound like a person who means it, or like a computer reading? If a line sounds flat for what is happening, which one, and how should it sound?
5. Mouths: does each speaker's mouth move with their own words, and rest when someone else talks?
6. Sound: is a word buried, cut off or said wrong? Does the music change when the mood does?
7. Slips: do clothes, hair, props or positions change between shots? Does anything pass through something else, flicker or leave part of the screen empty?
8. Leaving: at what second would you scroll away, and why?

If it tells a story:
9. What is the one unusual idea, and is it shown happening as well as said?
10. What does the main character want, and what do they risk to get it?
11. Does the ending use something we already saw?

If it is a tutorial, demo or ad:
9. Is it clear what this is, and what the viewer gets from it?
10. Can someone follow each step, and does each one stay up long enough?
11. Is the result shown, and is the next thing to do clear?

Answer with a list, most important first. For each problem give:
- the start and end time
- exactly what you saw or heard
- one fix
- sure or not sure

List at most 6. Fewer is fine, and "no problems found" is a good answer. Don't make any up.
Don't give scores or a ranking.
End with how you took in the sound, how many frames a second you saw, and what you couldn't judge.
```

## 5. Check every problem before passing it on

Reviewers that hear and see well still miss things and get things wrong. Never pass on a note you haven't tried to check.

**Something seen:** save 8 frames spread over the time it gives, then look at them. `SECONDS` is how long the problem lasts. For a flicker or a jump, use 0.5, so the frames are close together. If it isn't there, drop the note.

```bash
ffmpeg -y -ss START -t SECONDS -i "VIDEO" -vf "fps=8/SECONDS,scale=200:-2,tile=8x1" -frames:v 1 check-1.jpg
```

**Something heard:** a claim about volume or silence can be measured. Compare the level at that time with the seconds around it. If the project has separate voice and music files, measure those instead.

```bash
ffmpeg -hide_banner -ss START -t SECONDS -i "VIDEO" -map 0:a:0 -af volumedetect -f null -
```

**Acting, pace and mood** can't be measured. Keep those notes and label them **heard only**, so the user knows to listen for themselves.

Reviewers can point to a flat line and still not say that the whole voice sounds computer-made. Always suggest that the user plays 10 seconds with the sound on. If they say the voice is off, trust them over the review.

## 6. Report it

Put this after the checker results and the muted-first notes, under its own heading:

| Time | Problem | Fix | Checked |
|---|---|---|---|
| 0:12-0:14 | The voice says the red door, but the blue one opens | Change the word to "blue" | Seen |
| 0:20-0:23 | The rescue line sounds calm | Record it again, out of breath | Heard only |

- Start with the one fix that would help most.
- Say how many notes you dropped because they didn't check out.
- Leave out any scores. Two good reviewers can score the same voice 5 and 9.
- Say that this is an opinion. The user decides.

## Two reviewers

A second model is worth it for a video that matters, and it needs its own yes. Give it the same prompt and don't show it the first answer. Put problems that both found at the top. A problem only one found can still be real, so check it the same way.
