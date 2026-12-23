#!/usr/bin/env python3
"""Check vertical short-form videos locally, with no AI and no network.

Usage: python3 check_short.py VIDEO [--json] [--frames-dir DIR] [--allow-silent]
           [--min-duration SEC] [--max-duration SEC] [--max-silence SEC] [--max-static SEC]
           [--bar-check auto|strict|off] [--min-bar PERCENT]
           [--platform NAME] [--html] [--report-html FILE.html]
       python3 check_short.py --batch FOLDER [same options]
       python3 check_short.py --diff OLD_VIDEO NEW_VIDEO [same options, except the HTML ones]
       python3 check_short.py --version

Exit codes: 0 = PASS or WARN, 1 = FAIL, 2 = could not check.
Needs Python 3.9+ and ffmpeg (which includes ffprobe).
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

if __package__:  # installed with pip
    from . import compare, html_report, presets
else:  # run straight from the scripts folder
    import compare
    import html_report
    import presets

VERSION = "1.1.0"  # keep in step with SKILL.md and pyproject.toml
WIDTH, HEIGHT = 1080, 1920
MIN_WIDTH = 720          # 9:16 videos at least this wide only get a WARN for their size
ASPECT_TOLERANCE = 0.01  # 1 percent
TIMEOUT_SECONDS = 600
FRAME_NAMES = ("start", "25pct", "50pct", "75pct", "end")
SHEET_NAME = "shorts-qa-contact-sheet.png"
HTML_NAME = "shorts-qa-report.html"

# Limits below are this project's starting points, not platform rules.
SAMPLE_SIZE = (270, 480)  # small copies are enough to judge bars
MIN_BAR = 0.03          # ignore dark edges thinner than 3 percent of the picture
MAX_BARS = 0.85         # if this much is black, it is a background, not bars
BLACK_LEVEL = 20        # this dark or darker counts as black (0 to 255)
BRIGHT_LEVEL = 36       # clearly brighter than black
SPECKS = 0.02           # a line can have this share of brighter dots and still count as black
HELD_SHARE = 0.3        # how often a bar's edge must be seen in the same place
EDGE_DEPTHS = (2, 8)    # how many lines inside the edge to look for picture
EDGE_FILL = 0.8         # how much of those lines must show picture
MISSING_END = 0.5       # damaged, and the picture stops this many seconds early = cut off
HELD_END = 0.1          # a last picture shown for longer than this many seconds is being held
BAR_FAIL_SHARE = 0.5    # bars in over half the frames = FAIL
BAR_WARN_SHARE = 0.1    # bars in over a tenth of the frames = WARN
CUT_SCORE = 0.2         # how different two frames must be to count as a cut (0 to 1)
SMALL_SIZE = (18, 32)   # tiny grey copies are enough to spot flashes
FLASH_SECONDS = 0.3     # look this far on both sides of a jump for the same picture
FLASH_LIGHT = 25        # a flash changes the average brightness by at least this much (0 to 255)
FLASH_MATCH = 0.85      # how alike the pictures around a flash must be (1 = same)
FLASH_TRACE = 0.75      # how much of the shot must still show through the flash itself (1 = all)
FLASH_BLANK = 8         # or the flash is this close to one plain colour (0 to 255)
FADE_SECONDS = 1.0      # a fade to black can start this long before the black
FADE_KEEP = 0.8         # a picture this bright, next to the brightest one before the fade, is clear enough
FREEZE_NOISE = 0.003    # differences smaller than this count as "nothing moved"
SLOW_SHOT = 3.0         # shots averaging longer than this many seconds are slow
SILENCE_DB = -40        # quieter than this counts as silence
MUTE_DB = -45           # a track with a lower average is effectively mute
CLIP_DB = -0.05         # peaks at (or rounding to) 0 dB may be distorted

LIMIT_OPTIONS = ("min_duration", "max_duration", "max_silence", "max_static", "allow_silent",
                 "bar_check", "min_bar")
INSTALL_FFMPEG = {  # keep in step with README.md
    "darwin": "On a Mac with Homebrew: brew install ffmpeg",
    "win32": "On Windows: winget install Gyan.FFmpeg",
    "linux": "On Ubuntu or Debian: sudo apt install ffmpeg",
}
# Only read local files, even if the input is a playlist that points online.
LOCAL_ONLY = ["-protocol_whitelist", "file"]


class CannotCheck(Exception):
    """The video could not be checked at all (this is not a FAIL)."""


def number(value):
    """Return a positive finite float, or None."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def clock(value):
    """Turn an 'HH:MM:SS.sss' tag (used by MKV and WebM) into seconds."""
    try:
        hours, minutes, seconds = str(value).split(":")
        return number(int(hours) * 3600 + int(minutes) * 60 + float(seconds))
    except ValueError:
        return None


def run(command, text=True, folder=None):
    try:
        return subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True,
                              text=text, errors="replace" if text else None, timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise CannotCheck(f"{Path(command[0]).name} took longer than {TIMEOUT_SECONDS} seconds.")


def probe(ffprobe, video):
    if not video.stat().st_size:
        raise CannotCheck(f"'{video.name}' is empty (0 bytes). Export or download it again.")
    result = run([ffprobe, "-v", "error", *LOCAL_ONLY, "-show_format", "-show_streams",
                  "-of", "json", "-i", str(video)])
    if result.returncode != 0:
        raise CannotCheck(f"ffprobe could not read '{video.name}'. It may be damaged, cut off or not a video. "
                          "Try playing it, then export it again.")
    info = json.loads(result.stdout)
    kind = info.get("format", {}).get("format_name", "")
    if kind == "image2" or kind.endswith("_pipe"):  # ffprobe's names for still pictures
        raise CannotCheck(f"'{video.name}' is a picture, not a video.")
    return info


def picture_length(ffprobe, video, stream):
    """Return how many seconds the stored pictures really cover, counting how long the last one is shown."""
    result = run([ffprobe, "-v", "error", *LOCAL_ONLY, "-select_streams", str(stream["index"]),
                  "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0", "-i", str(video)])
    starts, ends = [], []
    for line in result.stdout.splitlines():
        try:
            start, length = (float(value) for value in line.split(",")[:2])
        except ValueError:  # "N/A" means the file does not say
            continue
        starts.append(start)
        ends.append(start + length)
    # Trimmed videos can hide earlier pictures before time 0. Viewers never see them, so don't count them.
    return max(ends) - max(0, min(starts)) if ends else 0


def main_video_stream(info):
    """Return the first real video stream, ignoring embedded cover art."""
    for stream in info.get("streams", []):
        is_cover = stream.get("disposition", {}).get("attached_pic")
        if stream.get("codec_type") == "video" and not is_cover:
            return stream
    raise CannotCheck("the file has no video in it. Check that you exported the picture as well as the sound.")


def rotation(stream):
    """Return (degrees, filter needed to turn the picture upright).

    ffmpeg obeys the usual rotation data by itself. It ignores the older text-only 'rotate'
    tag, so that one needs a filter.
    """
    def degrees(value):
        try:
            return round(float(value)) % 360
        except (TypeError, ValueError, OverflowError):
            return 0

    for item in stream.get("side_data_list", []):
        if "rotation" in item:
            return degrees(item["rotation"]), ""
    tags = {name.lower(): value for name, value in stream.get("tags", {}).items()}
    turn = degrees(tags.get("rotate"))
    return turn, {90: "transpose=clock,", 180: "hflip,vflip,", 270: "transpose=cclock,"}.get(turn, "")


def displayed_size(stream):
    """Return (width, height, aspect) as a viewer sees it.

    Phones often store a sideways picture plus a 'rotate me' note, and some
    files use non-square pixels. Both change what the viewer sees.
    """
    width, height = stream.get("width", 0), stream.get("height", 0)
    if not width or not height:
        raise CannotCheck("the video's width and height could not be read.")
    pixel_shape = 1.0
    try:
        across, down = (int(n) for n in stream.get("sample_aspect_ratio", "1:1").split(":"))
        if across > 0 and down > 0:
            pixel_shape = across / down
    except ValueError:
        pass
    aspect = width * pixel_shape / height

    if rotation(stream)[0] % 180 == 90:
        width, height, aspect = height, width, 1 / aspect
    return width, height, aspect


def extract_frames(ffmpeg, video, stream, seconds, folder, zones, held_from, before_black=None):
    """Save five stills plus the safe-zone sheet. Return (saved names, failed names).

    `held_from` is when the last picture starts, if the video holds it until the end, or None.
    `before_black` is when to take the "end" still if the video ends in black, or None.
    ffmpeg runs inside `folder` and only sees plain file names, because it can misread a
    folder name such as "100%d", "a:b" or "-out".
    """
    targets = [folder / f"shorts-qa-{i}-{name}.jpg" for i, name in enumerate(FRAME_NAMES, 1)]
    sheet = folder / SHEET_NAME
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for target in [*targets, sheet, folder / HTML_NAME]:  # Old pictures must never be mistaken for new ones.
            target.unlink(missing_ok=True)
    except OSError as error:
        raise CannotCheck(f"the frames folder cannot be used ({error.strerror}).")

    # The last picture can sit a little before the reported end, so step back if needed.
    end_times = [max(0, seconds - back) for back in (0.1, 0.5, 1.0)]
    times = [[0], [seconds * 0.25], [seconds * 0.5], [seconds * 0.75], end_times]
    for target, options in zip(targets, times):
        if held_from is not None and options[0] >= held_from:
            options = [*options, max(0, held_from - 0.01)]
        for at in options:
            save_still(ffmpeg, video, stream, at, target)
            if was_saved(target):
                break
    # Only swap a black end still that was really saved. A cut-off file has none, and must still fail.
    if before_black is not None and was_saved(targets[-1]):
        save_still(ffmpeg, video, stream, max(0, before_black - 0.01), targets[-1])
    if all(was_saved(target) for target in targets):
        make_sheet(ffmpeg, targets, sheet, zones)
    names = {True: [], False: []}
    for target in [*targets, sheet]:
        names[was_saved(target)].append(target.name)
    return names[True], names[False]


def save_still(ffmpeg, video, stream, at, target):
    run([ffmpeg, "-v", "error", "-nostdin", "-y", *LOCAL_ONLY,
         "-ss", f"{at:.3f}", "-i", str(video), "-map", f"0:{stream['index']}",
         "-vf", f"{rotation(stream)[1]}null", "-frames:v", "1", "-q:v", "3", "-update", "1", target.name],
        folder=target.parent)


def was_saved(path):
    # ffmpeg can report success without writing a picture, so look at the file itself.
    return path.is_file() and path.stat().st_size > 0


def make_sheet(ffmpeg, frames, sheet, zones):
    """Put the frames side by side with the commonly covered areas tinted."""
    boxes = ",".join(f"drawbox=x=iw*{x}:y=ih*{y}:w=iw*{w}:h=ih*{h}:color={presets.ZONE_COLORS[name]}@{alpha}:t={edge}"
                     for name, (x, y, w, h) in zones.items() for alpha, edge in ((0.3, "fill"), (1, 3)))
    chains = [f"[{i}:v]scale=360:640:force_original_aspect_ratio=decrease,"
              f"pad=360:640:-1:-1:gray,setsar=1,format=rgb24,{boxes},pad=372:652:6:6:white[f{i}]"
              for i in range(len(frames))]
    joined = "".join(f"[f{i}]" for i in range(len(frames)))
    inputs = [part for frame in frames for part in ("-i", frame.name)]
    run([ffmpeg, "-v", "error", "-nostdin", "-y", *inputs, "-filter_complex",
         ";".join(chains) + f";{joined}hstack=inputs={len(frames)}",
         "-frames:v", "1", "-update", "1", sheet.name], folder=sheet.parent)


def scan_picture(ffmpeg, video, stream, seconds, max_static):
    """Watch the whole picture once. Return cut times, frozen stretches, when the last picture
    starts, where a cut-off file stops (or None), flash times, and the black ending (or None)."""
    filters = ("setpts=PTS-STARTPTS,scale=270:480,format=yuv420p,"
               f"freezedetect=n={FREEZE_NOISE}:d={max_static},"
               "select='gte(scene,0)',signalstats,metadata=print:file=-,"
               # Renumber the tiny copies, so ffmpeg writes one for each picture. It may repeat the last one.
               f"scale={SMALL_SIZE[0]}:{SMALL_SIZE[1]},format=gray,settb=1/25,setpts=N,fps=25")
    try:
        with tempfile.TemporaryDirectory() as folder:
            result = run([ffmpeg, "-v", "error", "-nostdin", *LOCAL_ONLY, "-t", f"{seconds:.3f}",
                          "-i", str(video), "-map", f"0:{stream['index']}", "-vf", filters,
                          "-r", "25", "-f", "rawvideo", "small.raw"], folder=folder)
            small = Path(folder, "small.raw")
            raw = small.read_bytes() if small.is_file() else b""
    except OSError as error:
        raise CannotCheck(f"temporary files cannot be saved ({error.strerror}).")
    jumps, times, brightest, frozen, at, gap = [], [], [], [], None, 0
    for line in result.stdout.splitlines():
        if line.startswith("frame:"):
            before, at = at, float(line.rsplit("pts_time:", 1)[1])
            gap = at - before if before is not None else 0  # time between the last two pictures
            times.append(at)
            continue
        key, _, value = line.partition("=")
        name = key.rsplit(".", 1)[-1]
        if name == "scene_score" and float(value) >= CUT_SCORE:
            jumps.append(len(times) - 1)
        elif name == "YMAX":  # video stores black as 16 and white as 235
            brightest.append((float(value) - 16) * 255 / 219)
        elif name == "freeze_start":
            frozen.append([float(value), seconds])  # stays open if it lasts to the end
        elif name == "freeze_end" and frozen:
            frozen[-1][1] = float(value)
    if result.returncode != 0 or at is None:
        raise CannotCheck("ffmpeg could not scan the picture. The file may be damaged.")
    # A held last frame can also end early, so only call it cut off if ffmpeg reported damage too.
    stops = round(at, 2) if result.stderr.strip() and seconds - at > MISSING_END + gap else None
    size = SMALL_SIZE[0] * SMALL_SIZE[1]
    copies = [raw[start:start + size] for start in range(0, len(raw), size)][:len(times)]
    if len(raw) < size * len(times):  # some are missing, so they can't be matched to the pictures
        copies = []
    flashes = [jump for jump in jumps if copies and is_flash(copies, times, jump)]
    cuts = [jump for jump in jumps if jump not in flashes]
    return ([round(times[cut], 2) for cut in cuts], gaps(frozen, seconds), at, stops,
            [round(times[flash], 2) for flash in flashes], black_ending(copies, brightest, times, cuts))


def light(copy):
    return sum(copy) / len(copy)


def likeness(first, second):
    """Compare two tiny pictures while ignoring overall brightness. 1 = same, 0 or less = unrelated."""
    middle, other = light(first), light(second)
    shared = sum((a - middle) * (b - other) for a, b in zip(first, second))
    spread = math.sqrt(sum((a - middle) ** 2 for a in first) * sum((b - other) ** 2 for b in second))
    return shared / spread if spread else 0


def spread(copy):
    middle = light(copy)
    return math.sqrt(sum((value - middle) ** 2 for value in copy) / len(copy))


def is_flash(copies, times, jump):
    """True if the light jumps and the same picture then comes back, so it is not a new shot.

    The bright or dark pictures in between must be blank or still show the same shot.
    Otherwise it is a quick cutaway, which is a real cut.
    """
    near = [i for i, at in enumerate(times) if abs(at - times[jump]) <= FLASH_SECONDS + 0.001]
    after = near[-1]
    for before in {max(near[0] - 1, 0), jump - 1}:  # a very short flash can jump twice, so look further back too
        sides = copies[before], copies[after]
        lit = [copy for copy in copies[before:after]
               if min(abs(light(copy) - light(side)) for side in sides) >= FLASH_LIGHT]
        if (lit and likeness(*sides) >= FLASH_MATCH
                and all(spread(copy) <= FLASH_BLANK or max(likeness(copy, side) for side in sides) >= FLASH_TRACE
                        for copy in lit)):
            return True
    return False


def black_ending(copies, brightest, times, cuts):
    """Return (when the last clear picture is shown, when the black starts), or None."""
    start = len(copies)
    while start and len(brightest) == len(copies) and brightest[start - 1] <= BLACK_LEVEL:
        start -= 1
    if start in (0, len(copies)):  # all black, or no black ending
        return None
    # Skip the dim part of a fade, but stay inside the last shot.
    shot = max((cut for cut in cuts if cut < start), default=0)
    fade = [i for i in range(shot, start) if times[start] - times[i] <= FADE_SECONDS] or [start - 1]
    enough = FADE_KEEP * max(light(copies[i]) for i in fade)
    return times[max(i for i in fade if light(copies[i]) >= enough)], times[start]


def scan_sound(ffmpeg, video, stream, seconds, max_silence):
    """Listen to the whole track once. Return (mean dB, peak dB, silent gaps), or None if it is empty."""
    # Padding to the picture's length means a track that starts late or ends early counts as silence.
    filters = (f"volumedetect,aresample=async=1:first_pts=0,apad=whole_dur={seconds:.3f},"
               f"silencedetect=noise={SILENCE_DB}dB:d={max_silence}")
    result = run([ffmpeg, "-hide_banner", "-nostats", "-nostdin", *LOCAL_ONLY,
                  "-t", f"{seconds:.3f}", "-i", str(video), "-map", f"0:{stream['index']}",
                  "-af", filters, "-f", "null", "-"])
    samples = re.findall(r"n_samples: (\d+)", result.stderr)  # ffmpeg can print an extra 0 while it sets up
    if result.returncode == 0 and samples and not any(map(int, samples)):
        return None  # a track with nothing in it is the same as no track
    mean = re.findall(r"mean_volume: (\S+) dB", result.stderr)
    peak = re.findall(r"max_volume: (\S+) dB", result.stderr)
    if result.returncode != 0 or not mean or not peak:
        raise CannotCheck("ffmpeg could not scan the audio track. The file may be damaged.")
    silent = []
    for kind, value in re.findall(r"silence_(start|end): (\S+)", result.stderr):
        if kind == "start":
            silent.append([float(value), seconds])  # stays open if it lasts to the end
        elif silent:
            silent[-1][1] = float(value)
    return float(mean[-1]), float(peak[-1]), gaps(silent, seconds)


def gaps(pairs, seconds):
    """Tidy [start, end] pairs so they stay inside the video."""
    tidy = [[round(max(0, start), 2), round(min(end, seconds), 2)] for start, end in pairs]
    return [pair for pair in tidy if pair[1] > pair[0]]


def describe(pairs):
    return ", ".join(f"{start:.2f}s to {end:.2f}s" for start, end in pairs)


def sample_frames(ffmpeg, video, stream, seconds):
    """Return small copies of frames spread evenly across the video, as raw RGB bytes."""
    rate = max(8 / seconds, min(2, 40 / seconds))  # two a second, but never under 8 or over 40
    width, height = SAMPLE_SIZE
    result = run([ffmpeg, "-v", "error", "-nostdin", *LOCAL_ONLY, "-t", f"{seconds:.3f}",
                  "-i", str(video), "-map", f"0:{stream['index']}",
                  "-vf", f"{rotation(stream)[1]}setpts=PTS-STARTPTS,fps={rate:.4f},scale={width}:{height},format=rgb24",
                  "-f", "rawvideo", "-"], text=False)
    size = width * height * 3
    frames = [result.stdout[at:at + size] for at in range(0, len(result.stdout) - size + 1, size)]
    if result.returncode != 0 or not frames:
        raise CannotCheck("ffmpeg could not scan the picture. The file may be damaged.")
    return frames


def brighter_than(frame, level):
    """Return one byte per pixel: 1 where any colour is brighter than `level`, else 0."""
    table = bytes(int(value > level) for value in range(256))
    mask = 0
    for colour in range(3):
        mask |= int.from_bytes(frame[colour::3].translate(table), "big")
    return mask.to_bytes(len(frame) // 3, "big")


def find_bars(frames, sideways, min_bar):
    """Look for a dark strip on two opposite sides. Return None, or what was found.

    A real bar is flat black, holds still, and ends in a sharp straight edge that runs the
    whole way across. Dark scenes fade out, and text or objects on black don't reach the sides.
    """
    width, height = SAMPLE_SIZE
    size, length = (width, height) if sideways else (height, width)

    def lines(mask):
        if sideways:
            return [mask[x::width] for x in range(width)]
        return [mask[y * width:(y + 1) * width] for y in range(height)]

    looks = []  # for each frame: thickness of both dark strips, and the bright pixels
    for frame in frames:
        lit = [i for i, line in enumerate(lines(brighter_than(frame, BLACK_LEVEL)))
               if sum(line) > length * SPECKS]
        if lit:  # a fully black frame says nothing about bars
            looks.append((lit[0], size - 1 - lit[-1], lines(brighter_than(frame, BRIGHT_LEVEL))))
    if not looks:
        return None
    thinnest = size * min_bar
    spot = tuple(min(look[side] for look in looks) for side in (0, 1))  # dark in every frame
    if min(spot) < thinnest:  # not there the whole time, so use the most common position
        steady = Counter(look[:2] for look in looks if min(look[:2]) >= thinnest)
        if not steady:
            return None
        spot = steady.most_common(1)[0][0]
    barred = [look for look in looks if look[0] >= spot[0] - 1 and look[1] >= spot[1] - 1]

    def is_real_edge(side):
        held = [look[2] for look in barred if abs(look[side] - spot[side]) <= 1]
        if len(held) < len(barred) * HELD_SHARE:
            return False
        for depth in EDGE_DEPTHS:  # just inside the picture, then a little further in
            row = spot[side] + depth
            row = row if side == 0 else size - 1 - row
            if not 0 <= row < size:
                return False
            # Add up all frames, so dark footage with real bars still shows its full edge.
            seen = bytes(map(max, zip(*(rows[row] for rows in held)))) if len(held) > 1 else held[0][row]
            end = max(1, round(length * MIN_BAR))
            if sum(seen) < length * EDGE_FILL or not any(seen[:end]) or not any(seen[-end:]):
                return False
        return True

    covered = sum(spot) / size
    return {"side": "left and right" if sideways else "top and bottom",
            "share_of_frames": round(len(barred) / len(looks), 2), "covered": round(covered, 2),
            "certain": covered <= MAX_BARS and is_real_edge(0) and is_real_edge(1)}


def bars_result(frames, mode, min_bar):
    """Judge black bars. `frames` is None when the check is switched off."""
    if frames is None:
        return "SKIP", "switched off by --bar-check off", {}
    if not any(any(brighter_than(frame, BLACK_LEVEL)) for frame in frames):
        return "FAIL", "the picture is black all the way through", {"share_of_frames": 1.0}
    found = [bars for bars in (find_bars(frames, sideways, min_bar) for sideways in (False, True))
             if bars and bars["share_of_frames"] > BAR_WARN_SHARE]
    if not found:
        return "PASS", "no steady black bars found", {"share_of_frames": 0.0, "covered": 0.0}
    worst = max(found, key=lambda bars: (bars["certain"], bars["share_of_frames"], bars["covered"]))
    detail = (f"{worst['side']}, covering {worst['covered']:.0%} of the picture "
              f"in {worst['share_of_frames']:.0%} of frames")
    if not worst["certain"]:
        detail = f"dark areas {detail}; this looks like a dark scene or black background, not clear bars"
    fails = worst["share_of_frames"] > BAR_FAIL_SHARE and (worst["certain"] or mode == "strict")
    return "FAIL" if fails else "WARN", detail, worst


def resolution_result(width, height, right_shape):
    """Judge the size as a viewer sees it. The right shape at another size is only a WARN."""
    data = {"width": width, "height": height}
    if (width, height) == (WIDTH, HEIGHT):
        return "PASS", f"{width}x{height} (need {WIDTH}x{HEIGHT})", data
    if not right_shape or width < MIN_WIDTH:
        return "FAIL", f"{width}x{height} (need {WIDTH}x{HEIGHT})", data
    if abs(width / height / (WIDTH / HEIGHT) - 1) > ASPECT_TOLERANCE:
        return "WARN", f"stored as {width}x{height} and stretched to 9:16 (need {WIDTH}x{HEIGHT})", data
    note = "lower" if width * height < WIDTH * HEIGHT else "higher"
    effect = "so it may look soft" if note == "lower" else "which is more than apps usually show"
    return "WARN", f"{width}x{height} is 9:16 but {note} than {WIDTH}x{HEIGHT}, {effect}", data


def pacing_result(cuts, flashes, seconds):
    average = seconds / (len(cuts) + 1)
    shown = round(average, 1)  # judge the number people see, so the label and the result always agree
    detail = (f"about {shown:.1f}s per shot, {len(cuts)} cut{'' if len(cuts) == 1 else 's'} "
              f"found{', not counting brief flashes' if flashes else ''} (slow above {SLOW_SHOT:g}s)")
    return ("WARN" if shown > SLOW_SHOT else "PASS"), detail, {
        "average_shot_seconds": round(average, 2), "cuts": cuts, "ignored_flashes": flashes}


def sound_results(sound, args):
    """Judge the audio track. `sound` is None when there is no track."""
    silent_ok = " (allowed by --allow-silent)" if args.allow_silent else ""
    if sound is None:
        return [("audio_track", "Audio track", "SKIP" if args.allow_silent else "FAIL",
                 "no audio track" + silent_ok, {"present": False}),
                ("loudness", "Loudness", "SKIP", "no audio to measure", {}),
                ("dead_air", "Dead air", "SKIP", "no audio to measure", {})]
    mean, peak, silent = sound
    levels = {"mean_db": mean, "peak_db": peak}
    text = f"average {mean:.1f} dB, peak {peak:.1f} dB"
    results = [("audio_track", "Audio track", "PASS", "found", {"present": True})]
    if mean < MUTE_DB:
        return results + [
            ("loudness", "Loudness", "SKIP" if args.allow_silent else "FAIL",
             f"effectively mute, {text}{silent_ok}", levels),
            ("dead_air", "Dead air", "SKIP", "the whole track is effectively mute", {})]
    if peak >= CLIP_DB:
        results.append(("loudness", "Loudness", "WARN", f"peaks hit 0 dB and may distort, {text}", levels))
    else:
        results.append(("loudness", "Loudness", "PASS", text, levels))
    detail = f"silent at {describe(silent)}" if silent else f"no silent gap of {args.max_silence:g}s or more"
    results.append(("dead_air", "Dead air", "WARN" if silent else "PASS", detail, {"gaps": silent}))
    return results


def fix_for(check_id, status, data):
    """Return one plain next step for a FAIL or WARN, or None."""
    if status not in ("FAIL", "WARN"):
        return None
    if check_id == "black_bars" and not data.get("certain", True):
        return "Look at the safe-zone sheet. If the black is on purpose, leave it. If not, zoom in to fill the screen."
    if check_id == "black_bars" and "certain" not in data:
        return "Export again. The picture is completely black."
    if check_id == "duration" and data["picture_stops"] is not None:
        return "The file looks cut off. Play it to the end, then export or download it again."
    if check_id == "resolution" and status == "WARN":
        return f"Set your editor's export size to {WIDTH}x{HEIGHT} if you can."
    if check_id == "loudness" and status == "FAIL":
        return "Turn the sound up, or check that the right audio track was exported."
    if check_id == "cut_pacing":
        return "Cut away sooner or add movement. If one long shot is on purpose, leave it."
    return {
        "resolution": f"Export at {WIDTH}x{HEIGHT}.",
        "aspect_ratio": "Export in a 9:16 vertical shape with square pixels.",
        "duration": "Trim or extend the video to fit the allowed length.",
        "black_bars": "Zoom or crop the picture until it fills the whole screen.",
        "audio_track": "Add an audio track and export again.",
        "loudness": "Lower the volume a little so the peaks stay under 0 dB.",
        "dead_air": "Trim the silent parts or fill them with sound.",
        "frozen_picture": "Add a cut, zoom or movement during the still parts.",
        "key_frames": "The file may be cut off. Play it to the end and export it again. Also check for free disk space.",
    }[check_id]


def find_tools():
    """Return the paths of ffmpeg and ffprobe."""
    tools = {name: shutil.which(name) for name in ("ffmpeg", "ffprobe")}
    missing = [name for name, path in tools.items() if not path]
    if missing:
        command = INSTALL_FFMPEG.get(sys.platform)
        raise CannotCheck(f"{' and '.join(missing)} not found. Install ffmpeg, then run this again. "
                          f"{f'{command}. ' if command else ''}Other ways: https://ffmpeg.org/download.html")
    return {name: os.path.abspath(path) for name, path in tools.items()}


def check(video, folder, args):
    """Check one video, save its pictures in `folder`, and return the report as a dictionary."""
    tools = find_tools()
    ffmpeg = tools["ffmpeg"]
    video = Path(video)
    if os.path.isdir(video):
        raise CannotCheck(f"'{video.resolve().name}' is a folder. Use --batch to check a folder.")
    if not os.path.isfile(video):  # unlike Path.is_file, this copes with names that are too long
        raise CannotCheck(f"no file found named '{video.name}'.")
    video = video.resolve()

    info = probe(tools["ffprobe"], video)
    stream = main_video_stream(info)
    width, height, aspect = displayed_size(stream)
    total = number(info.get("format", {}).get("duration"))
    video_seconds = (number(stream.get("duration"))
                     or clock(stream.get("tags", {}).get("DURATION")) or total)
    seconds = total or video_seconds
    if not seconds:
        raise CannotCheck("the video's duration could not be read.")

    # A video over the limit already fails, so never scan further than the limit.
    scan_seconds = min(video_seconds, args.max_duration)
    cuts, frozen, last, stops, flashes, black = scan_picture(ffmpeg, video, stream, scan_seconds, args.max_static)
    samples = None if args.bar_check == "off" else sample_frames(ffmpeg, video, stream, scan_seconds)
    audio = next((s for s in info["streams"] if s.get("codec_type") == "audio"), None)
    sound = scan_sound(ffmpeg, video, audio, scan_seconds, args.max_silence) if audio else None
    # Holding the last picture is fine, but a cut-off file looks similar, so the file has to prove it.
    held = (scan_seconds == video_seconds and video_seconds - last > HELD_END
            and picture_length(tools["ffprobe"], video, stream) >= video_seconds - HELD_END)
    if scan_seconds < video_seconds or black and black[1] <= video_seconds * 0.75:
        black = None  # the real ending was not seen, or the black is too long to be just an ending
    # The scan counts from the first picture, but seeking counts from the start of the file.
    late = max(0, (number(stream.get("start_time")) or 0) - (number(info.get("format", {}).get("start_time")) or 0))
    saved, failed = extract_frames(ffmpeg, video, stream, video_seconds, Path(folder),
                                   presets.load()[args.platform]["zones"], last if held else None,
                                   before_black=black[0] + late if black else None)

    right_shape = abs(aspect / (WIDTH / HEIGHT) - 1) <= ASPECT_TOLERANCE

    def verdict(passed):
        return "PASS" if passed else "FAIL"

    results = [
        ("resolution", "Resolution", *resolution_result(width, height, right_shape)),
        ("aspect_ratio", "Aspect ratio", verdict(right_shape),
         f"{aspect:.4f} (need {WIDTH / HEIGHT:.4f}, which is 9:16)", {"ratio": round(aspect, 4)}),
        ("duration", "Duration", verdict(args.min_duration <= seconds <= args.max_duration and stops is None),
         f"{seconds:.2f}s (allowed {args.min_duration:g}s to {args.max_duration:g}s)"
         + (f", but the file is damaged and its picture stops at {stops:.2f}s" if stops is not None else ""),
         {"seconds": round(seconds, 2), "scanned_seconds": round(scan_seconds, 2),
          "over_limit": video_seconds > args.max_duration, "picture_stops": stops}),
        ("black_bars", "Black bars", *bars_result(samples, args.bar_check, args.min_bar / 100)),
        *sound_results(sound, args),
        ("cut_pacing", "Cut pacing", *pacing_result(cuts, flashes, scan_seconds)),
        ("frozen_picture", "Frozen picture", "WARN" if frozen else "PASS",
         f"nothing moves at {describe(frozen)}" if frozen
         else f"no still stretch of {args.max_static:g}s or more", {"stretches": frozen}),
        ("key_frames", "Key frames", verdict(not failed),
         "could not save " + ", ".join(failed) if failed
         else f"{len(FRAME_NAMES)} stills and 1 safe-zone sheet saved"
         + (f" (it ends in black from {black[1]:.2f}s, so the end still is from {black[0]:.2f}s)" if black else ""),
         {"files": saved, "black_from": round(black[1], 2) if black else None}),
    ]
    checks = []
    for check_id, name, status, detail, data in results:
        checks.append({"id": check_id, "name": name, "status": status, "detail": detail,
                       "fix": fix_for(check_id, status, data), "data": data})
    statuses = [status for _, _, status, _, _ in results]
    return {
        "file": video.name,
        "platform": args.platform,
        "changed_settings": changed_settings(args),
        "result": next((s for s in ("FAIL", "WARN") if s in statuses), "PASS"),
        "checks": checks,
    }


def changed_settings(args):
    """List every limit that is not the default, so a loosened check is never hidden."""
    normal = vars(build_parser().parse_args(["video"]))
    return {name: value for name, value in vars(args).items()
            if name in LIMIT_OPTIONS and value != normal[name]}


def print_settings(report):
    if report["changed_settings"]:
        print("Changed settings: " + ", ".join(
            f"{name.replace('_', '-')} = {'on' if value is True else value}"
            for name, value in report["changed_settings"].items()))


def print_report(report):
    print(f"shorts-qa report: {report['file']}")
    print_settings(report)
    for item in report["checks"]:
        print(f"[{item['status']}] {item['name']}: {item['detail']}")
        if item["fix"]:
            print(f"       Fix: {item['fix']}")
    print(f"RESULT: {report['result']}")


def html_target(args, *inputs):
    """Return where the HTML report goes, or None. Clears any old report there."""
    if not args.html and not args.report_html:
        return None
    target = Path(args.report_html) if args.report_html else Path(args.frames_dir) / HTML_NAME
    try:
        if target.suffix.lower() not in (".html", ".htm") or target.resolve() in [Path(i).resolve() for i in inputs]:
            raise CannotCheck("--report-html needs a file name that ends in .html.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)  # An old report must never be mistaken for a new one.
    except OSError as error:
        raise CannotCheck(f"the HTML report cannot be saved ({error.strerror}).")
    return target


def small_stills(ffmpeg, folder):
    """Return small JPEG copies of the saved stills, for the HTML report."""
    stills = []
    for number_, name in enumerate(FRAME_NAMES, 1):
        source = Path(folder) / f"shorts-qa-{number_}-{name}.jpg"
        if was_saved(source):
            result = run([ffmpeg, "-v", "error", "-nostdin", "-i", source.name, "-vf", "scale=360:-2",
                          "-q:v", "4", "-f", "mjpeg", "-"], text=False, folder=Path(folder))
            stills.append((name.replace("pct", "%"), result.stdout))
    return stills


def positive(text):
    value = number(text)
    if value is None:
        raise argparse.ArgumentTypeError("must be a number above 0")
    return value


def build_parser():
    parser = argparse.ArgumentParser(description="Check a vertical short-form video locally.")
    parser.add_argument("video", nargs="?", help="video file to check (never modified)")
    parser.add_argument("--batch", metavar="FOLDER", help="check every video directly inside this folder")
    parser.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"), help="compare two versions of a video")
    parser.add_argument("--frames-dir", default="shorts-qa-frames",
                        help="where to save key frames (default: %(default)s)")
    parser.add_argument("--min-duration", type=positive, default=3, metavar="SEC",
                        help="shortest allowed length (default: %(default)s)")
    parser.add_argument("--max-duration", type=positive, default=180, metavar="SEC",
                        help="longest allowed length (default: %(default)s)")
    parser.add_argument("--max-silence", type=positive, default=0.8, metavar="SEC",
                        help="warn about silent gaps this long (default: %(default)s)")
    parser.add_argument("--max-static", type=positive, default=4.0, metavar="SEC",
                        help="warn if the picture freezes this long (default: %(default)s)")
    parser.add_argument("--platform", choices=sorted(presets.load()), default="shorts",
                        help="which app's estimated safe zones to draw (default: %(default)s)")
    parser.add_argument("--html", action="store_true",
                        help=f"also save {HTML_NAME} in the frames folder")
    parser.add_argument("--report-html", metavar="FILE.html", help="save the HTML report here instead")
    parser.add_argument("--allow-silent", action="store_true",
                        help="accept a video with no audio track or an effectively mute one")
    parser.add_argument("--bar-check", choices=("auto", "strict", "off"), default="auto",
                        help="auto: only warn when dark edges might be a dark scene; "
                             "strict: fail those too; off: skip the check (default: %(default)s)")
    parser.add_argument("--min-bar", type=positive, default=MIN_BAR * 100, metavar="PERCENT",
                        help="ignore bars thinner than this share of the picture (default: %(default)s)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--version", action="version", version=f"shorts-qa {VERSION}")
    return parser


def save_page(page, text):
    try:
        page.write_text(text, encoding="utf-8", errors="xmlcharrefreplace")
    except OSError as error:
        raise CannotCheck(f"the HTML report cannot be saved ({error.strerror}).")


def run_single(args):
    page = html_target(args, args.video)
    report = check(args.video, args.frames_dir, args)
    if page:
        save_page(page, single_page(report, args.frames_dir))
    return report, print_report, page


def single_page(report, folder):
    stills = small_stills(find_tools()["ffmpeg"], folder)
    return html_report.video_page(report, stills, presets.load()[report["platform"]], presets.ZONE_COLORS)


def run_batch(args):
    find_tools()
    if not os.path.isdir(args.batch):
        raise CannotCheck(f"no folder found named '{Path(args.batch).name}'.")
    try:
        videos = compare.find_videos(args.batch)
    except OSError as error:
        raise CannotCheck(f"the folder '{Path(args.batch).name}' cannot be opened ({error.strerror}).")
    if not videos:
        raise CannotCheck(f"no videos found directly inside '{Path(args.batch).resolve().name}'.")
    page = html_target(args, *videos)

    def check_one(video):
        folder = Path(args.frames_dir) / video.name  # its own folder, so pictures never mix
        try:
            report = check(video, folder, args)
            if page:
                save_page(folder / HTML_NAME, single_page(report, folder))
            return report
        except CannotCheck as problem:  # one bad file must not stop the rest
            return {"result": "ERROR", "error": str(problem)}

    report = compare.batch(videos, check_one)
    report.update(platform=args.platform, changed_settings=changed_settings(args))
    if page:
        # Links only work when the page sits next to the folders it points to.
        save_page(page, html_report.batch_page(report, HTML_NAME if not args.report_html else None))
    return report, compare.print_batch, page


def run_diff(args):
    reports = []
    for label, video in zip(("old", "new"), args.diff):
        try:
            reports.append(check(video, Path(args.frames_dir) / label, args))
        except CannotCheck as problem:
            raise CannotCheck(f"{label} video: {problem}")
    report = compare.diff(*reports)
    report.update(platform=args.platform, changed_settings=changed_settings(args))
    return report, compare.print_diff, None


def protect_names(words, parser):
    """Turn a file called '-clip.mp4' into './-clip.mp4', so it is not mistaken for an option."""
    options = {name for action in parser._actions for name in action.option_strings}
    return [f"./{word}" if word.startswith("-") and word not in options and os.path.exists(word) else word
            for word in words]


def main():
    for stream in (sys.stdout, sys.stderr):  # never crash on a name this terminal can't show
        stream.reconfigure(errors="backslashreplace")
    try:
        parser = build_parser()
    except presets.BadPreset as problem:
        print(f"ERROR: {problem}\nRESULT: COULD NOT CHECK", file=sys.stderr)
        return 2
    args = parser.parse_args(protect_names(sys.argv[1:], parser))
    if sum(bool(mode) for mode in (args.video, args.batch, args.diff)) != 1:
        parser.error("give one video, or --batch FOLDER, or --diff OLD NEW")
    if args.diff and (args.html or args.report_html):
        parser.error("the HTML report works with one video or --batch, not with --diff")
    if args.min_duration > args.max_duration:
        parser.error("--min-duration cannot be larger than --max-duration")
    try:
        mode = run_batch if args.batch else run_diff if args.diff else run_single
        report, show, page = mode(args)
    except CannotCheck as problem:
        if args.json:
            error = {"result": "ERROR", "error": str(problem)}
            print(json.dumps({"file": Path(args.video).name, **error} if args.video else error))
        else:
            print(f"ERROR: {problem}", file=sys.stderr)
            print("RESULT: COULD NOT CHECK", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        show(report)
        if show is not print_report:
            print_settings(report)
        if page:
            # A full path could show private folder names, so only a path typed relative to here is printed whole.
            print(f"HTML report saved: {page.name if page.is_absolute() else page}")
    return {"FAIL": 1, "ERROR": 2}.get(report["result"], 0)


if __name__ == "__main__":
    sys.exit(main())
