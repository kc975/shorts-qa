#!/usr/bin/env python3
"""Check videos locally before you post them, with no AI and no network.

Usage: python3 check_short.py VIDEO [--json] [--frames-dir DIR] [--allow-silent]
           [--min-duration SEC] [--max-duration SEC] [--max-silence SEC] [--max-static SEC] [--max-black SEC]
           [--bar-check auto|strict|off] [--min-bar PERCENT] [--check-first-frame] [--check-vfr]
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
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

if __package__:  # installed with pip
    from . import compare, html_report, presets
else:  # run straight from the scripts folder
    import compare
    import html_report
    import presets

VERSION = "1.3.1"  # keep in step with SKILL.md and pyproject.toml
MIN_SHORT_SIDE = 720     # the right shape, with a short side of at least this, only gets a WARN for its size
ASPECT_TOLERANCE = 0.01  # 1 percent
TIMEOUT_SECONDS = 600
FRAME_NAMES = ("start", "25pct", "50pct", "75pct", "end")
STILL_NAMES = tuple(f"shorts-qa-{i}-{name}.jpg" for i, name in enumerate(FRAME_NAMES, 1))
SHEET_NAME = "shorts-qa-contact-sheet.png"
SHOTS_NAME = "shorts-qa-every-shot.jpg"
HTML_NAME = "shorts-qa-report.html"

# Limits below are this project's starting points, not platform rules.
SAMPLE_SIDE = 270       # small copies, with a short side this long, are enough to judge bars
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
SMALL_SIDE = 18         # tiny grey copies are enough to spot flashes
SHEET_SIDE = 360        # short side of each picture on the safe-zone sheets
SHOT_SECONDS = 3        # take another picture for every this many seconds inside one shot
MAX_SHOTS = 30          # but no more than this many in all
FLASH_SECONDS = 0.3     # look this far on both sides of a jump for the same picture
FLASH_LIGHT = 25        # a flash changes the average brightness by at least this much (0 to 255)
FLASH_MATCH = 0.85      # how alike the pictures around a flash must be (1 = same)
FLASH_TRACE = 0.75      # how much of the shot must still show through the flash itself (1 = all)
FLASH_BLANK = 8         # or the flash is this close to one plain colour (0 to 255)
SAME_SHOT = 0.8         # two pictures in a row this alike, apart from their brightness, show the same shot
SAME_SHOT_LIGHT = 15    # and this much brighter or darker means a lamp flickered or something burst with light
ECHO_MATCH = 0.5        # right after a cut, a picture this much like the last one belongs to that cut
FADE_SECONDS = 1.0      # a fade to black can start this long before the black
FADE_KEEP = 0.8         # a picture this bright, next to the brightest one before the fade, is clear enough
STRIP_DARK = 48         # an empty strip is at least this dark (0 to 255)
STRIP_FLAT = 10         # and this close to one plain colour
STRIP_STEP = 35         # the picture past its edge is at least this much brighter
STRIP_FILL = 0.8        # along at least this share of the edge
STRIP_DETAIL = 10       # and that picture varies this much, so it is not a second plain block
STRIP_BEYOND = 0.2      # the picture must stay that much brighter this far past the edge, or it is only a caption
STRIP_MIN = 0.08        # ignore strips thinner than this share of the picture
STRIP_MAX = 0.35        # a thicker one is more likely part of the scene
STRIP_SECONDS = 0.5     # a strip must hold still this long
STRIP_SHARE = 0.5       # one that is there for more of the video than this is a design choice
SLAB_BLACK = 8          # a flickering block is this close to pure black (0 to 255)
SLAB_CHANGE = 30        # a pixel this much lighter or darker has really changed
SLAB_REACH = 4          # look this many pictures to each side for the same picture without the block
SLAB_SECONDS = 0.15     # but never further away in time than this
SLAB_MIN = 0.08         # a block covers at least this share of the picture
SLAB_BOX = 0.75         # and fits in a box no bigger than this share, so it is not the whole picture
SLAB_FILL = 0.7         # that box is mostly black
SLAB_LIT = 0.05         # this share of the picture must stay lit outside it
SLAB_ELSE = 0.2         # at most this share of the rest may change
SLAB_MOVED = 0.2        # and little black may sit elsewhere in the next picture over, as a passing object would
SLAB_JOIN = 0.5         # blinks closer together than this are listed as one stretch
BAR_SAMPLES = 60        # look at this many pictures for bars, so a share is right to within 2 percent
FREEZE_NOISE = 0.003    # differences smaller than this count as "nothing moved"
SILENCE_DB = -40        # quieter than this counts as silence
MUTE_DB = -45           # a track with a lower average is effectively mute
QUIET_LUFS = -20        # 6 dB under the common -14 target, so clearly quieter than other videos
VERY_QUIET_LUFS = -24   # quieter than US television aims for (ATSC A/85)
NO_LUFS = -70           # the meter shows this when there is too little sound to measure
SOUND_TAIL = 1.0        # sound may outlast the picture by this many seconds, such as a ringing last note
CLIP_DB = -0.05         # peaks at (or rounding to) 0 dB may be distorted
CLIP_SHARE = 0.00003    # but only if at least this share of the sound sits flat at the top, not one stray peak
QUIET_PART = 12         # a part this many LU quieter than the whole video stands out
QUIET_SECONDS = 1.5     # if it lasts at least this long
FAINT_LUFS = -60        # anything quieter than this is as good as silent
METER_SECONDS = 0.4     # the loudness meter looks this far back each time
SIDE_GAP = 15           # one side this many dB quieter than the other is nearly gone
MONO_LOSS = 10          # losing this many dB when both sides are added together means they cancel out
LOW_RATE = 22050        # sound stored at a lower rate than this has no clear high notes, like a phone call
BROKEN_PARTS = 2        # this many damaged pieces is worth a warning. Healthy clips, even roughly trimmed ones, had none

MAX_LISTED = 10         # silent or still stretches to write out before only counting the rest
LONG_VIDEO = 300        # tell people to wait if there is more than this many seconds to scan

LIMIT_OPTIONS = ("min_duration", "max_duration", "max_silence", "max_static", "max_black", "allow_silent",
                 "bar_check", "min_bar", "check_first_frame", "check_vfr")
INSTALL_FFMPEG = {  # keep in step with README.md
    "darwin": "On a Mac with Homebrew: brew install ffmpeg",
    "win32": "On Windows: winget install Gyan.FFmpeg",
    "linux": "On Ubuntu or Debian: sudo apt install ffmpeg",
}
# Only read local files, even if the input is a playlist that points online.
LOCAL_ONLY = ["-protocol_whitelist", "file"]


class CannotCheck(Exception):
    """The video could not be checked at all (this is not a FAIL)."""


def scaled(size, short_side):
    """Shrink (width, height) so its short side is `short_side`."""
    return tuple(round(side * short_side / min(size)) for side in size)


def shape_name(size):
    """Turn (1080, 1920) into '9:16'."""
    common = math.gcd(*size)
    return f"{size[0] // common}:{size[1] // common}"


def timestamp(value):
    """Return a finite float, or None."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def number(value):
    """Return a positive finite float, or None."""
    result = timestamp(value)
    return result if result is not None and result > 0 else None


def clock(value):
    """Turn an 'HH:MM:SS.sss' tag (used by MKV and WebM) into seconds."""
    try:
        hours, minutes, seconds = str(value).split(":")
        return number(int(hours) * 3600 + int(minutes) * 60 + float(seconds))
    except ValueError:
        return None


def run(command, text=True, folder=None, seconds=0):
    """Run ffmpeg or ffprobe. `seconds` is how much video it has to play through, so long ones get longer."""
    limit = max(TIMEOUT_SECONDS, round(seconds))
    try:
        return subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True,
                              text=text, errors="replace" if text else None, timeout=limit)
    except subprocess.TimeoutExpired:
        raise CannotCheck(f"{Path(command[0]).name} took longer than {limit} seconds.")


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


def is_cut_short(video):
    """True if an MP4 or MOV file ends before the picture and sound data it says it holds."""
    size, at = video.stat().st_size, 0
    with video.open("rb") as file:
        while at + 8 <= size:  # these files are a row of boxes, and each one starts with its length and name
            file.seek(at)
            head = file.read(16)
            length = int.from_bytes(head[:4], "big")
            if length == 1:  # too big for the short number, so the real length comes after the name
                length = int.from_bytes(head[8:], "big")
            if length < 8:  # 0 means "until the end of the file"
                return False
            at += length
            if at > size:
                return head[4:8] == b"mdat"
    return False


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


def extract_frames(ffmpeg, video, stream, seconds, folder, preset, held_from, before_black=None, late=0):
    """Save five stills plus the safe-zone sheet. Return (saved names, failed names).

    `held_from` is when the last picture starts, if the video holds it until the end, or None.
    `before_black` is when to take the "end" still if the video ends in black, or None.
    ffmpeg runs inside `folder` and only sees plain file names, because it can misread a
    folder name such as "100%d", "a:b" or "-out".
    """
    names = (*STILL_NAMES, SHEET_NAME)
    saved, failed = [], []
    try:
        folder.mkdir(parents=True, exist_ok=True)
        # Old pictures must never be mistaken for new ones.
        for name in (*names, SHOTS_NAME, HTML_NAME):
            (folder / name).unlink(missing_ok=True)
        # Another run may clear the folder at any moment, so build the pictures out of its reach.
        with tempfile.TemporaryDirectory(dir=folder, prefix=".shorts-qa-") as private:
            targets = [Path(private, name) for name in names]
            save_frames(ffmpeg, video, stream, seconds, targets, preset, held_from, before_black, late)
            for target in targets:
                if was_saved(target):
                    os.replace(target, folder / target.name)
                    saved.append(target.name)
                else:
                    failed.append(target.name)
    except OSError as error:
        raise CannotCheck(f"the frames folder cannot be used ({error.strerror}).")
    return saved, failed


def save_frames(ffmpeg, video, stream, seconds, targets, preset, held_from, before_black, late):
    """Save the five stills and then the sheet to `targets`."""
    *targets, sheet = targets
    # The last picture can sit a little before the reported end, so step back if needed.
    end_times = [max(0, seconds - back) for back in (0.1, 0.5, 1.0)]
    times = [[0], [seconds * 0.25], [seconds * 0.5], [seconds * 0.75], end_times]
    for target, options in zip(targets, times):
        if held_from is not None and options[0] >= held_from:
            options = [*options, max(0, held_from - 0.01)]
        for at in options:
            save_still(ffmpeg, video, stream, late + at, target)
            if was_saved(target):
                break
    # Only swap a black end still that was really saved. A cut-off file has none, and must still fail.
    if before_black is not None and was_saved(targets[-1]):
        save_still(ffmpeg, video, stream, max(0, late + before_black - 0.01), targets[-1])
    if all(was_saved(target) for target in targets):
        make_sheet(ffmpeg, targets, sheet, preset)


def save_still(ffmpeg, video, stream, at, target, resize="null"):
    run([ffmpeg, "-v", "error", "-nostdin", "-y", *LOCAL_ONLY,
         "-ss", f"{at:.3f}", "-i", str(video), "-map", f"0:{stream['index']}",
         "-vf", f"{rotation(stream)[1]}{resize}", "-frames:v", "1", "-q:v", "3", "-update", "1", target.name],
        folder=target.parent)


def shot_moments(cuts, seconds):
    """Return (list of moments to take a picture, number of shots, number of shots with a picture).

    Every shot gets one from its middle, and a long shot gets more, because its text can change.
    """
    edges = [0, *cuts, seconds]
    moments = []  # (time, which shot)
    for shot, (start, end) in enumerate(zip(edges, edges[1:])):
        parts = max(1, math.ceil((end - start) / SHOT_SECONDS))
        moments += [(start + (end - start) * (part + 0.5) / parts, shot) for part in range(parts)]
    if len(moments) > MAX_SHOTS:  # spread them out evenly over the video
        moments = [moments[int((at + 0.5) * len(moments) / MAX_SHOTS)] for at in range(MAX_SHOTS)]
    return [at for at, _ in moments], len(edges) - 1, len({shot for _, shot in moments})


def save_shots(ffmpeg, video, stream, moments, late, folder, preset, held_from=None):
    """Save one sheet with a picture from each moment, coloured boxes included. Return [(time, small JPEG)]."""
    width, height = scaled(preset["size"], SHEET_SIDE)
    columns = 3 if width > height else 6
    try:
        with tempfile.TemporaryDirectory(dir=folder, prefix=".shorts-qa-") as private:
            def one(item):
                target = Path(private, f"shot-{item[0]:02d}.jpg")
                resize = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                          f"pad={width}:{height}:-1:-1:gray,setsar=1")
                save_still(ffmpeg, video, stream, item[1] + late, target, resize)
                if not was_saved(target) and held_from is not None and item[1] >= held_from:
                    save_still(ffmpeg, video, stream, max(0, held_from + late - 0.01), target, resize)
                return item[1], target
            with ThreadPoolExecutor(3) as pool:
                taken = [(at, target) for at, target in pool.map(one, enumerate(moments)) if was_saved(target)]
            if not taken:
                return []
            for place, (_, target) in enumerate(taken):  # ffmpeg reads numbered pictures without gaps
                target.rename(Path(private, f"ready-{place:02d}.jpg"))
            sheet = Path(private, SHOTS_NAME)
            rows = math.ceil(len(taken) / columns)
            run([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", "ready-%02d.jpg", "-vf",
                 f"format=rgb24,{zone_boxes(preset)},pad={width + 12}:{height + 12}:6:6:white,"
                 f"tile={min(columns, len(taken))}x{rows}:color=white",
                 "-frames:v", "1", "-q:v", "3", "-update", "1", sheet.name], folder=Path(private))
            if not was_saved(sheet):
                return []
            shots = [(at, Path(private, f"ready-{place:02d}.jpg").read_bytes()) for place, (at, _) in enumerate(taken)]
            os.replace(sheet, folder / SHOTS_NAME)
            return shots
    except OSError as error:
        raise CannotCheck(f"the frames folder cannot be used ({error.strerror}).")


def was_saved(path):
    # ffmpeg can report success without writing a picture, so look at the file itself.
    return path.is_file() and path.stat().st_size > 0


def zone_boxes(preset):
    """Return the ffmpeg filters that draw the areas an app covers."""
    return ",".join(f"drawbox=x=iw*{x}:y=ih*{y}:w=iw*{w}:h=ih*{h}:color={presets.ZONE_COLORS[name]}@{alpha}:t={edge}"
                    for name, (x, y, w, h) in preset["zones"].items() for alpha, edge in ((0.3, "fill"), (1, 3)))


def make_sheet(ffmpeg, frames, sheet, preset):
    """Put the frames together with the commonly covered areas tinted. Wide ones are stacked so they stay readable."""
    width, height = scaled(preset["size"], SHEET_SIDE)
    chains = [f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
              f"pad={width}:{height}:-1:-1:gray,setsar=1,format=rgb24,{zone_boxes(preset)},"
              f"pad={width + 12}:{height + 12}:6:6:white[f{i}]"
              for i in range(len(frames))]
    joined = "".join(f"[f{i}]" for i in range(len(frames)))
    inputs = [part for frame in frames for part in ("-i", frame.name)]
    run([ffmpeg, "-v", "error", "-nostdin", "-y", *inputs, "-filter_complex",
         ";".join(chains) + f";{joined}{'vstack' if width > height else 'hstack'}=inputs={len(frames)}",
         "-frames:v", "1", "-update", "1", sheet.name], folder=sheet.parent)


def scan_picture(ffmpeg, video, stream, seconds, max_static, shape=tuple(presets.SIZE.values()),
                 max_black=presets.LIMITS["max_black"], check_vfr=False):
    """Watch the whole picture once. Return cut times, frozen stretches, when the last picture
    starts, where a cut-off file stops (or None), flash times, the black ending (or None), black stretches,
    the tiny grey copies with their times, the number of damaged pieces, the brightest level of each frame,
    and (if requested) its timestamp ticks."""
    (width, height), tiny = scaled(shape, SAMPLE_SIDE), scaled(shape, SMALL_SIDE)
    filters = (f"{rotation(stream)[1]}setpts=PTS-STARTPTS,scale={width}:{height},format=yuv420p,"
               # It can't see how long the last picture stays up, so ask for shorter ones and measure them below.
               f"freezedetect=n={FREEZE_NOISE}:d={max_static * 0.75:.3f},"
               "select='gte(scene,0)',signalstats,metadata=print:file=-,"
               # Renumber the tiny copies, so ffmpeg writes one for each picture. It may repeat the last one.
               f"scale={tiny[0]}:{tiny[1]},format=gray,settb=1/25,setpts=N,fps=25")
    try:
        with tempfile.TemporaryDirectory() as folder:
            result = run([ffmpeg, "-v", "repeat+level+warning", "-nostdin", *LOCAL_ONLY, "-t", f"{seconds:.3f}",
                          "-i", str(video), "-map", f"0:{stream['index']}", "-vf", filters,
                          "-r", "25", "-f", "rawvideo", "small.raw"], folder=folder, seconds=seconds)
            small = Path(folder, "small.raw")
            raw = small.read_bytes() if small.is_file() else b""
    except OSError as error:
        raise CannotCheck(f"temporary files cannot be saved ({error.strerror}).")
    jumps, times, brightest, frozen, at, gap = [], [], [], [], None, 0
    ticks = []
    for line in result.stdout.splitlines():
        if line.startswith("frame:"):
            before, at = at, float(line.rsplit("pts_time:", 1)[1])
            gap = at - before if before is not None else 0  # time between the last two pictures
            times.append(at)
            if check_vfr:
                # These are the original presentation ticks, before the copies are renumbered.
                # Unlike pts_time, the integer pts value has not been rounded for printing.
                pts = re.search(r"\bpts:\s*(-?\d+)\b", line)
                ticks.append(int(pts.group(1)) if pts else None)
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
    stops = round(at, 2) if re.search(r"\[(error|fatal)\]", result.stderr) and seconds - at > MISSING_END + gap else None
    frozen = [pair for pair in gaps(frozen, seconds) if round(pair[1] - pair[0], 2) >= max_static]
    size = tiny[0] * tiny[1]
    copies = [raw[start:start + size] for start in range(0, len(raw), size)][:len(times)]
    if len(raw) < size * len(times):  # some are missing, so they can't be matched to the pictures
        copies = []
    if copies:
        jumps = [jump for jump in jumps if not is_echo(copies, jumps, jump)]
    flashes = [jump for jump in jumps if copies and (is_flash(copies, times, jump) or is_light_change(copies, jump))]
    cuts = [jump for jump in jumps if jump not in flashes]
    black = gaps(black_stretches(brightest, times, seconds, max_black), seconds)
    return ([round(times[cut], 2) for cut in cuts], frozen, at, stops,
            [round(times[flash], 2) for flash in flashes], black_ending(copies, brightest, times, cuts), black, (copies, times),
            broken_parts(result.stderr), brightest, ticks)


def frame_rate_result(ticks, seconds, time_base=None):
    """Check whether decoded pictures are evenly spaced, allowing timestamp rounding."""
    data = {"frames": len(ticks), "scanned_seconds": round(seconds, 2), "variable": None}
    if len(ticks) < 3 or any(tick is None for tick in ticks):
        return "WARN", "could not determine the frame timing in the scanned part", data
    gaps = [b - a for a, b in zip(ticks, ticks[1:])]
    steps, span = len(gaps), ticks[-1] - ticks[0]
    # A constant rate may have alternating gaps after millisecond rounding in
    # MKV, even after remuxing to a finer time base. Allow one source tick or
    # one millisecond, whichever is larger, without allowing cumulative drift.
    try:
        base = Fraction(time_base)
        tolerance = max(1, Fraction(1, 1000) / base) if base > 0 else 1
    except (TypeError, ValueError, ZeroDivisionError):
        tolerance = 1
    regular = (0 < min(gaps) and max(gaps) - min(gaps) <= tolerance
               and all(abs((tick - ticks[0]) * steps - i * span) <= tolerance * steps
                       for i, tick in enumerate(ticks)))
    data["variable"] = not regular
    if regular:
        return "PASS", "pictures are evenly spaced in the scanned part", data
    return "WARN", "pictures are unevenly spaced (variable frame rate) in the scanned part", data


def first_frame_result(brightest, times):
    """Check decoded pictures using the same black level as the black-scene scan."""
    if not times or len(brightest) != len(times) or not all(
            math.isfinite(level) and math.isfinite(at) for level, at in zip(brightest, times)):
        return "WARN", "could not determine if the first picture is black", {"first_visible_seconds": None}
    first_visible = next((at for level, at in zip(brightest, times) if level > BLACK_LEVEL), None)
    if first_visible is None:
        return "WARN", "no non-black picture found in the scanned part", {"first_visible_seconds": None}
    data = {"first_visible_seconds": round(first_visible, 2)}
    if brightest[0] > BLACK_LEVEL:
        return "PASS", "the first picture is not black", data
    return "WARN", f"first picture is black; picture appears at {first_visible:.2f}s", data


def black_stretches(brightest, times, seconds, max_black):
    """Return [start, end] for every completely black stretch of at least `max_black` seconds.

    An ending may be twice as long, because fading out is normal. An opening may only be half as long,
    because people decide in the first moment whether to keep watching.
    """
    found, start = [], None
    for level, at in zip([*brightest, 255], [*times, seconds]):  # the extra bright one closes a black ending
        if level <= BLACK_LEVEL:
            start = at if start is None else start
        elif start is not None:
            allowed = 0.5 if start == times[0] else 2 if at == seconds else 1
            if round(at - start, 2) >= round(max_black * allowed, 2):
                found.append([start, at])
            start = None
    return found


def outside(pairs, black, share=0.9):
    """Leave out stretches that are mostly inside another problem, so one problem is not reported twice."""
    def covered(start, end):
        return sum(max(0, min(end, b) - max(start, a)) for a, b in black) / (end - start)
    return [pair for pair in pairs if covered(*pair) < share]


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


def is_echo(copies, jumps, jump):
    """True if this is the second half of one cut. The first movement after a cut often scores as a jump too."""
    return jump - 1 in jumps and likeness(copies[jump - 1], copies[jump]) >= ECHO_MATCH


def is_light_change(copies, jump):
    """True if only the light changed, such as a lamp that flickers or goes out. The shot goes on."""
    before, now = copies[jump - 1], copies[jump]
    return abs(light(now) - light(before)) >= SAME_SHOT_LIGHT and likeness(before, now) >= SAME_SHOT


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


def dark_edge(copy, across, side):
    """Return the lines of a tiny picture, starting at `side`, and how many of the first ones are one flat dark colour."""
    if side in ("top", "bottom"):
        lines = [copy[at:at + across] for at in range(0, len(copy), across)]
    else:
        lines = [copy[x::across] for x in range(across)]
    if side in ("bottom", "right"):
        lines = lines[::-1]
    level, deep = light(lines[0]), 0
    while (level <= STRIP_DARK and deep < len(lines) and max(lines[deep]) - min(lines[deep]) <= STRIP_FLAT
           and abs(light(lines[deep]) - level) <= STRIP_FLAT):
        deep += 1
    return lines, deep


def edge_strip(copy, across, side):
    """Return (lines deep, brightness) of a flat dark strip along one side that ends in a hard edge, or None."""
    lines, deep = dark_edge(copy, across, side)
    level = light(lines[0])
    if not len(lines) * STRIP_MIN <= deep <= len(lines) * STRIP_MAX:
        return None
    past = lines[deep + 1]  # skip one line, which shrinking can blend across the edge
    if sum(value - level >= STRIP_STEP for value in past) < len(past) * STRIP_FILL:
        return None
    for line in lines[deep + 1:deep + 1 + round(len(lines) * STRIP_BEYOND)]:
        if light(line) < level + STRIP_STEP:
            return None  # it is a dark background with a caption or title on it
    return (deep, level) if spread(b"".join(lines[deep + 1:])) >= STRIP_DETAIL else None


def find_strips(copies, times, seconds, across, side, opposite):
    """Return [start, end] stretches with an empty strip on this side only, if it is missing most of the video."""
    # To count as "there", a band only has to be dark at the very edge. It may hold a caption, or sit under a dark shot.
    there = sum(deep >= len(lines) * STRIP_MIN for lines, deep in (dark_edge(copy, across, side) for copy in copies))
    if there > len(copies) * STRIP_SHARE:
        return []
    found = [edge_strip(copy, across, side) for copy in copies]
    # Strips on both sides at once are bars, which the Black bars check judges.
    found = [strip if strip and not edge_strip(copy, across, opposite) else None
             for strip, copy in zip(found, copies)]
    ends = [*times[1:], seconds]
    stretches, start = [], None
    for at, strip in enumerate([*found, None]):
        if start is not None and not (strip and abs(strip[0] - found[start][0]) <= 1
                                      and abs(strip[1] - found[start][1]) <= STRIP_FLAT):
            if round(ends[at - 1] - times[start], 2) >= STRIP_SECONDS:
                stretches.append([times[start], ends[at - 1]])
            start = None
        if start is None and strip:
            start = at
    return stretches


def is_slab(before, copy, after, across):
    """True if a solid black block is in `copy` only, and the rest matches the pictures before and after."""
    size = len(copy)
    new = [at for at, value in enumerate(copy) if value <= SLAB_BLACK
           and before[at] - value >= SLAB_CHANGE and after[at] - value >= SLAB_CHANGE]
    if len(new) < size * SLAB_MIN:
        return False
    columns, rows = [at % across for at in new], [at // across for at in new]
    box = {y * across + x for y in range(min(rows), max(rows) + 1) for x in range(min(columns), max(columns) + 1)}
    if len(box) > size * SLAB_BOX or sum(copy[at] <= SLAB_BLACK for at in box) < len(box) * SLAB_FILL:
        return False
    rest = [at for at in range(size) if at not in box]
    if sum(copy[at] >= BRIGHT_LEVEL for at in rest) < size * SLAB_LIT:  # a blink of the whole picture
        return False
    return all(sum(abs(copy[at] - other[at]) >= SLAB_CHANGE for at in rest) <= len(rest) * SLAB_ELSE
               for other in (before, after))


def moved_black(other, copy):
    """Count the pixels that are black in `other` but clearly lit in `copy`."""
    return sum(was <= SLAB_BLACK and now - was >= SLAB_CHANGE for was, now in zip(other, copy))


def find_slabs(copies, times, seconds, across):
    """Return [start, end] stretches where a black block flickers on and off."""
    table = bytes(int(value <= SLAB_BLACK) for value in range(256))
    dark = [copy.translate(table).count(1) for copy in copies]
    stretches = []
    for at, copy in enumerate(copies):
        before = [i for i in range(max(0, at - SLAB_REACH), at) if times[at] - times[i] <= SLAB_SECONDS]
        after = [i for i in range(at + 1, min(len(copies), at + 1 + SLAB_REACH)) if times[i] - times[at] <= SLAB_SECONDS]
        # Only look closely when there is suddenly much more black than on both sides.
        if not before or not after:
            continue
        extra = dark[at] - max(min(dark[i] for i in side) for side in (before, after))
        if extra < len(copy) * SLAB_MIN:
            continue
        # A dark object passing by is also in the next picture over, just somewhere else.
        if any(moved_black(copies[i], copy) > extra * SLAB_MOVED for i in (at - 1, at + 1)):
            continue
        if any(is_slab(copies[b], copy, copies[a], across) for b in before for a in after):
            end = times[at + 1]
            if stretches and times[at] - stretches[-1][1] <= SLAB_JOIN:
                stretches[-1][1] = end
            else:
                stretches.append([times[at], end])
    return stretches


def glitch_result(copies, times, seconds, across, bar_sides="", broken=0):
    """Judge picture faults: a strip left empty on one side, a flickering black block, or damaged pictures.

    `across` is how wide the tiny copies are. `bar_sides` names the sides Black bars already reported.
    A completely black picture can't count as either one, so black scenes are not reported twice.
    """
    damage = [f"about {broken} pictures are damaged, so parts may look blocky or freeze"] if broken >= BROKEN_PARTS else []
    if not copies:
        return ("WARN" if damage else "PASS",
                "; ".join([*damage, "the rest was not checked, because the small copies did not match the video"]),
                {"stretches": [], "broken_parts": broken})
    strips = {}
    for side, opposite in (("top", "bottom"), ("bottom", "top"), ("left", "right"), ("right", "left")):
        if side not in bar_sides:
            found = gaps(find_strips(copies, times, seconds, across, side, opposite), seconds)
            if found:
                strips[side] = found
    slabs = gaps(find_slabs(copies, times, seconds, across), seconds)
    parts = [f"empty dark strip at the {side} at {describe(found)}" for side, found in strips.items()]
    if slabs:
        parts.append(f"black block flickers at {describe(slabs)}")
    parts += damage
    data = {"stretches": sorted([*slabs, *(pair for found in strips.values() for pair in found)]),
            "strips": strips, "slabs": slabs, "broken_parts": broken}
    return ("WARN", "; ".join(parts), data) if parts else (
        "PASS", "no one-sided strip or flickering black block found", data)


def scan_sound(ffmpeg, video, stream, seconds, max_silence):
    """Listen to the whole track once. Return what was measured as a dictionary, or None if the track is empty."""
    # Players cut off anything over 0 dB, so do the same before counting how much sits flat at the top.
    # Padding to the picture's length means a track that starts late or ends early counts as silence.
    # LUFS is how loud people hear it. Phones play a one-channel track on both speakers, so count it twice.
    # ffmpeg 4.4 (Ubuntu 22.04) stops with an error if the sound isn't put back in its usual format after ebur128.
    level = "astats=measure_overall=none:measure_perchannel=RMS_level"
    filters = ("aformat=sample_fmts=s16,volumedetect,astats=measure_overall=Peak_count:measure_perchannel=none,"
               "ebur128=framelog=info:dualmono=true,aformat=sample_fmts=fltp,"
               f"aresample=async=1:first_pts=0,apad=whole_dur={seconds:.3f},"
               f"silencedetect=noise={SILENCE_DB}dB:d={max_silence}"
               # Then measure left, right, and both added together, as a phone with one speaker plays them.
               + (f",{level},pan=mono|c0=0.5*c0+0.5*c1,{level}" if stream.get("channels") == 2 else ""))
    result = run([ffmpeg, "-hide_banner", "-v", "repeat+info", "-nostats", "-nostdin", *LOCAL_ONLY,
                  "-t", f"{seconds:.3f}", "-i", str(video), "-map", f"0:{stream['index']}",
                  "-af", filters, "-f", "null", "-"], seconds=seconds)

    def values(pattern):
        return [float(value) for value in re.findall(pattern, result.stderr)]

    samples = values(r"n_samples: (\d+)")  # ffmpeg can print an extra 0 while it sets up
    if result.returncode == 0 and samples and not any(samples):
        return None  # a track with nothing in it is the same as no track
    mean, peak = values(r"mean_volume: (\S+) dB"), values(r"max_volume: (\S+) dB")
    loud, flat = values(r"I:\s+(-?[\d.]+) LUFS"), values(r"\] Peak count: ([\d.]+)")
    if result.returncode != 0 or not mean or not peak:
        raise CannotCheck("ffmpeg could not scan the audio track. The file may be damaged.")
    silent = []
    for kind, value in re.findall(r"silence_(start|end): (\S+)", result.stderr):
        if kind == "start":
            silent.append([float(value), seconds])  # stays open if it lasts to the end
        elif silent:
            silent[-1][1] = float(value)
    silent = gaps(silent, seconds)
    lufs = loud[-1] if loud and loud[-1] > NO_LUFS else None
    meter = [(float(at), float(now)) for at, now in
             re.findall(r"\bt:\s*([\d.]+)\s.*?\bM:\s*(-?[\d.]+)", result.stderr)]
    # ffmpeg may print the mono result first, so tell them apart by filter: one has two channels, the other has one.
    volumes = {}
    for step, value in re.findall(r"astats_(\d+) @.*?RMS level dB: (\S+)", result.stderr):
        volumes.setdefault(step, []).append(float(value))
    sides = [value for group in sorted(volumes.values(), key=len, reverse=True) for value in group]
    channels = stream.get("channels") or 1
    return {"mean": mean[-1], "peak": peak[-1], "lufs": lufs, "silent": silent,
            "clipped": flat[-1] * channels / samples[-1] if flat and samples and samples[-1] else 0,
            "quiet_parts": outside(gaps(quiet_parts(meter, lufs), seconds), silent, 0.7),
            "sides": sides if sorted(map(len, volumes.values())) == [1, 2] else None,
            "rate": int(number(stream.get("sample_rate")) or 0), "broken": broken_parts(result.stderr)}


def broken_parts(messages):
    """Count the pieces ffmpeg could not decode, or only in part. (The second wording is from ffmpeg 6.0 and older.)

    The scans use "repeat", or ffmpeg would shorten the list to "Last message repeated 4 times".
    """
    return sum(map(messages.count, ("Error submitting packet to decoder", "Error while decoding stream",
                                    "corrupt decoded frame")))


def quiet_parts(meter, lufs):
    """Return [start, end] stretches that can be heard but are much quieter than the whole video.

    `meter` is (time, loudness) pairs, and each one looks back over the last METER_SECONDS.
    Complete silence is left out, because Dead air reports that.
    """
    found, start, last = [], None, 0
    for at, now in [*meter, (0, 0)]:  # the extra loud one closes a quiet ending
        if lufs is not None and FAINT_LUFS <= now < lufs - QUIET_PART:
            start, last = max(0, at - METER_SECONDS) if start is None else start, at
        elif start is not None:
            if last - start >= QUIET_SECONDS:
                found.append([start, last])
            start = None
    return found


def sides_problem(sides):
    """Return what is wrong between the left and right side, or None. `sides` is left, right and both added, in dB."""
    if sides is None or max(sides[:2]) < MUTE_DB:
        return None
    left, right, both = (max(value, -120) for value in sides)  # silence is measured as minus infinity
    if abs(left - right) >= SIDE_GAP:
        weak = "right" if left > right else "left"
        if min(left, right) < MUTE_DB:
            return f"the {weak} side is silent, so people with headphones hear it in one ear"
        return f"the {weak} side is {abs(left - right):.0f} dB quieter than the other"
    average = 10 * math.log10((10 ** (left / 10) + 10 ** (right / 10)) / 2)
    if average - both >= MONO_LOSS:
        return "the left and right sides cancel each other out, so it nearly vanishes on a phone with one speaker"
    return None


def gaps(pairs, seconds):
    """Tidy [start, end] pairs so they stay inside the video."""
    tidy = [[round(max(0, start), 2), round(min(end, seconds), 2)] for start, end in pairs]
    return [pair for pair in tidy if pair[1] > pair[0]]


def describe(pairs):
    """List the stretches. A long video can have dozens, so the rest are only counted (the JSON has them all)."""
    more = len(pairs) - MAX_LISTED
    return (", ".join(f"{start:.2f}s to {end:.2f}s" for start, end in pairs[:MAX_LISTED])
            + (f" and {more} more" if more > 0 else ""))


def sample_frames(ffmpeg, video, stream, seconds, sample):
    """Return small copies of frames spread evenly across the video, as raw RGB bytes. `sample` is their size."""
    rate = BAR_SAMPLES / seconds  # short videos may repeat a picture, which changes nothing
    width, height = sample
    result = run([ffmpeg, "-v", "error", "-nostdin", *LOCAL_ONLY, "-t", f"{seconds:.3f}",
                  "-i", str(video), "-map", f"0:{stream['index']}",
                  "-vf", f"{rotation(stream)[1]}setpts=PTS-STARTPTS,fps={rate:.4f},scale={width}:{height},format=rgb24",
                  "-f", "rawvideo", "-"], text=False, seconds=seconds)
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


def find_bars(frames, sample, sideways, min_bar):
    """Look for a dark strip on two opposite sides. Return None, or what was found.

    A real bar is flat black, holds still, and ends in a sharp straight edge that runs the
    whole way across. Dark scenes fade out, and text or objects on black don't reach the sides.
    """
    width, height = sample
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


def bars_result(frames, sample, mode, min_bar):
    """Judge black bars. `frames` is None when the check is switched off."""
    if frames is None:
        return "SKIP", "switched off by --bar-check off", {}
    if not any(any(brighter_than(frame, BLACK_LEVEL)) for frame in frames):
        return "FAIL", "the picture is black all the way through", {"share_of_frames": 1.0}
    found = [bars for bars in (find_bars(frames, sample, sideways, min_bar) for sideways in (False, True))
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


def resolution_result(width, height, right_shape, preset):
    """Judge the size as a viewer sees it. The right shape at another size is only a WARN, or a NOTE if it is larger."""
    data = {"width": width, "height": height}
    size, shape = preset["size"], shape_name(preset["size"])
    need = f"(need {size[0]}x{size[1]}{' or larger' if preset['larger_ok'] else ''})"
    if (width, height) == size:
        return "PASS", f"{width}x{height} {need}", data
    if not right_shape or min(width, height) < MIN_SHORT_SIDE:
        return "FAIL", f"{width}x{height} {need}", data
    if abs(width / height / (size[0] / size[1]) - 1) > ASPECT_TOLERANCE:
        return "WARN", f"stored as {width}x{height} and stretched to {shape} {need}", data
    note = "lower" if width * height < size[0] * size[1] else "higher"
    if note == "higher" and preset["larger_ok"]:
        return "PASS", f"{width}x{height} {need}", data
    effect = "so it may look soft" if note == "lower" else "which is more than apps usually show"
    return "WARN" if note == "lower" else "NOTE", f"{width}x{height} is {shape} but {note} than {size[0]}x{size[1]}, {effect}", data


def pacing_result(cuts, flashes, seconds, max_shot=presets.LIMITS["max_shot"]):
    average = seconds / (len(cuts) + 1)
    shown = round(average, 1)  # judge the number people see, so the label and the result always agree
    detail = (f"about {shown:.1f}s per shot, {len(cuts)} cut{'' if len(cuts) == 1 else 's'} "
              f"found{', not counting flashes or changing light' if flashes else ''} (slow above {max_shot:g}s)")
    return ("NOTE" if shown > max_shot else "PASS"), detail, {
        "average_shot_seconds": round(average, 2), "cuts": cuts, "ignored_flashes": flashes}


def sound_results(sound, args):
    """Judge the audio track. `sound` is None when there is no track."""
    silent_ok = " (allowed by --allow-silent)" if args.allow_silent else ""
    if sound is None:
        return [("audio_track", "Audio track", "SKIP" if args.allow_silent else "FAIL",
                 "no audio track" + silent_ok, {"present": False}),
                ("loudness", "Loudness", "SKIP", "no audio to measure", {}),
                ("dead_air", "Dead air", "SKIP", "no audio to measure", {})]
    mean, peak, lufs, silent = (sound[name] for name in ("mean", "peak", "lufs", "silent"))
    levels = {"mean_db": mean, "peak_db": peak, "lufs": lufs, "clipped_share": round(sound["clipped"], 6),
              "quiet_parts": sound["quiet_parts"]}
    text = f"average {mean:.1f} dB, peak {peak:.1f} dB"
    problem = sides_problem(sound["sides"])
    track = {"present": True, "broken_parts": sound["broken"], "sides_problem": problem, "sample_rate": sound["rate"]}
    faults = []
    if sound["broken"] >= BROKEN_PARTS:
        faults.append(f"part of the sound is damaged ({sound['broken']} pieces can't be played)")
    if problem and mean >= MUTE_DB:
        faults.append(problem)
    if 0 < sound["rate"] < LOW_RATE:
        faults.append(f"stored at only {sound['rate']} Hz, so it sounds dull, like a phone call")
    results = [("audio_track", "Audio track", "WARN" if faults else "PASS", "; ".join(faults) or "found", track)]
    if mean < MUTE_DB:
        return results + [
            ("loudness", "Loudness", "SKIP" if args.allow_silent else "FAIL",
             f"effectively mute, {text}{silent_ok}", levels),
            ("dead_air", "Dead air", "SKIP", "the whole track is effectively mute", {})]
    if lufs is not None:
        text = f"{lufs:.1f} LUFS, peak {peak:.1f} dB"
    status = "PASS"
    if peak >= CLIP_DB and sound["clipped"] >= CLIP_SHARE:
        status, text = "WARN", f"too loud for the file, so the peaks are cut off and may crackle, {text}"
    elif lufs is not None and lufs < QUIET_LUFS and not args.allow_silent:
        status, text = "WARN", f"{'very ' if lufs < VERY_QUIET_LUFS else ''}quiet, {text}"
    if sound["quiet_parts"] and not args.allow_silent:  # music between two lines looks the same, so it is only a NOTE
        status = "NOTE" if status == "PASS" else status
        text += f"; much quieter than the rest at {describe(sound['quiet_parts'])}"
    results.append(("loudness", "Loudness", status, text, levels))
    detail = f"silent at {describe(silent)}" if silent else f"no silent gap of {args.max_silence:g}s or more"
    results.append(("dead_air", "Dead air", "WARN" if silent else "PASS", detail, {"gaps": silent}))
    return results


def fix_for(check_id, status, data, size):
    """Return one plain next step for a FAIL or WARN, or None."""
    if status not in ("FAIL", "WARN"):
        return None
    if check_id == "black_bars" and not data.get("certain", True):
        return "Look at the safe-zone sheet. If the black is on purpose, leave it. If not, zoom in to fill the screen."
    if check_id == "black_bars" and "certain" not in data:
        return "Export again. The picture is completely black."
    if check_id == "duration" and data["picture_stops"] is not None:
        return "The file looks cut off. Play it to the end, then export or download it again."
    if check_id == "duration" and status == "WARN":
        return "The sound goes on after the picture stops. Trim the sound, or check that no scene is missing."
    if check_id == "resolution" and status == "WARN":
        return f"Set your editor's export size to {size[0]}x{size[1]} if you can."
    if check_id == "loudness" and status == "FAIL":
        return "Turn the sound up, or check that the right audio track was exported."
    if check_id == "loudness" and (data["peak_db"] < CLIP_DB or data["clipped_share"] < CLIP_SHARE):
        return "Turn the sound up. Around -14 LUFS is a common target. If it is quiet on purpose, leave it."
    if check_id == "black_scenes" and data["stretches"][0][0] == 0:
        return "Cut the black off the start, so the first thing people see is the video. Check any other times too."
    if check_id == "glitches" and data["broken_parts"] >= BROKEN_PARTS:
        return "Export or download the file again, then watch it to the end."
    if check_id == "frame_rate" and data["variable"] is None:
        return "Check the video timing if possible; too few usable picture times were read."
    if check_id == "audio_track":
        if status == "FAIL":
            return "Add an audio track and export again."
        steps = [("broken_parts", data["broken_parts"] >= BROKEN_PARTS, "Export or download the file again."),
                 ("sides", data["sides_problem"], "In your editor, set the voice to mono or centre it, then export again."),
                 ("rate", 0 < data["sample_rate"] < LOW_RATE, "Export the sound at 44100 or 48000 Hz from the original recording.")]
        return " ".join(step for _, wrong, step in steps if wrong)
    kind = "vertical" if size[0] < size[1] else "wide" if size[0] > size[1] else "square"
    return {
        "resolution": f"Export at {size[0]}x{size[1]}.",
        "aspect_ratio": f"Export in a {shape_name(size)} {kind} shape with square pixels.",
        "duration": "Trim or extend the video to fit the allowed length.",
        "black_bars": "Zoom or crop the picture until it fills the whole screen.",
        "loudness": "Turn the sound down before you export, so the peaks stay under 0 dB. Turning down the finished "
                    "video keeps the crackle.",
        "dead_air": "Trim the silent parts or fill them with sound.",
        "black_scenes": "Check that nothing is missing there. If the black is on purpose, leave it.",
        "frame_rate": "Export at a constant frame rate to avoid timing problems in some editors.",
        "first_frame": "Look at the first picture. Trim the black start if it is not on purpose. "
                       "If no picture appears, check the export.",
        "frozen_picture": "Add a cut, zoom or movement during the still parts.",
        "glitches": "Watch those times. Zoom the picture to fill any empty strip, and render a flickering part again. "
                    "If the strip is really something dark close to the camera, check that it doesn't block the view.",
        "key_frames": "The file may be cut off. Play it to the end and export it again. Also check for free disk space.",
    }[check_id]


def other_apps(aspect):
    """Suggest the --platform names that expect this shape, in case the user picked the wrong one."""
    names = [name for name, preset in presets.load().items()
             if abs(aspect / (preset["size"][0] / preset["size"][1]) - 1) <= ASPECT_TOLERANCE]
    listed = " or ".join(filter(None, [", ".join(names[:-1]), names[-1]])) if names else ""
    return f" If this shape is on purpose, check it with --platform {listed}." if names else ""


def find_tools():
    """Return the paths of ffmpeg and ffprobe."""
    tools = {name: shutil.which(name) for name in ("ffmpeg", "ffprobe")}
    missing = [name for name, path in tools.items() if not path]
    if missing:
        command = INSTALL_FFMPEG.get(sys.platform)
        raise CannotCheck(f"{' and '.join(missing)} not found. Install ffmpeg, then run this again. "
                          f"{f'{command}. ' if command else ''}Other ways: https://ffmpeg.org/download.html")
    return {name: os.path.abspath(path) for name, path in tools.items()}


def must_exist(video):
    """Say what is wrong with a mistyped name."""
    video = Path(video)
    if os.path.isdir(video):
        raise CannotCheck(f"'{video.resolve().name}' is a folder. Use --batch to check a folder.")
    if not os.path.isfile(video):  # unlike Path.is_file, this copes with names that are too long
        raise CannotCheck(f"no file found named '{video.name}'. Check the spelling, or type where it is, such as "
                          "Downloads/my-video.mp4. In most terminals you can drag the file into the window instead.")


def must_open(video):
    """Make sure this really is a video before anything from an earlier run is replaced."""
    tools = find_tools()
    must_exist(video)
    main_video_stream(probe(tools["ffprobe"], Path(video).resolve()))


def check(video, folder, args):
    """Check one video and save its pictures in `folder`. Return the report as a dictionary, and the shot pictures."""
    tools = find_tools()
    ffmpeg = tools["ffmpeg"]
    video = Path(video)
    must_exist(video)
    video = video.resolve()

    info = probe(tools["ffprobe"], video)
    stream = main_video_stream(info)
    width, height, aspect = displayed_size(stream)
    preset = presets.load()[args.platform]
    size, sample = preset["size"], scaled(preset["size"], SAMPLE_SIDE)
    container = info.get("format", {})
    total = number(container.get("duration"))
    stated_length = number(stream.get("duration"))
    video_seconds = stated_length or clock(stream.get("tags", {}).get("DURATION")) or total
    seconds = total or video_seconds
    if not seconds:
        raise CannotCheck("the video's duration could not be read.")

    # Use the corrected clock and still seeks only for MP4/MOV with a stated picture length.
    correct_picture_start = stated_length is not None and "mov" in container.get("format_name", "")
    start, file_start = stream.get("start_time"), container.get("start_time")
    if correct_picture_start:
        late = shot_late = max(0, (timestamp(start) or 0) - (timestamp(file_start) or 0))
    else:
        late = 0
        shot_late = max(0, (number(start) or 0) - (number(file_start) or 0))

    # A video over the limit already fails, so never scan further than the limit.
    scan_seconds = min(video_seconds, args.max_duration)
    if scan_seconds > LONG_VIDEO:
        print(f"Checking {scan_seconds / 60:.0f} minutes of video. This can take a few minutes.", file=sys.stderr)
    cuts, frozen, last, stops, flashes, black, dark, (copies, times), broken, brightest, ticks = scan_picture(
        ffmpeg, video, stream, scan_seconds, args.max_static, size, args.max_black, args.check_vfr)
    if stops is None and scan_seconds == video_seconds and is_cut_short(video):
        stops = round(last, 2)
    frozen = outside(frozen, dark)
    samples = None if args.bar_check == "off" else sample_frames(ffmpeg, video, stream, scan_seconds, sample)
    sounds = [s for s in info["streams"] if s.get("codec_type") == "audio"]
    # Players start with the track marked as the default, which is not always the first one.
    audio = next((s for s in sounds if s.get("disposition", {}).get("default")), sounds[0] if sounds else None)
    sound = scan_sound(ffmpeg, video, audio, scan_seconds, args.max_silence) if audio else None
    if sound and stops is not None:  # the silence after a cut-off is part of that problem, and trimming it won't help
        sound["silent"] = [pair for pair in gaps(sound["silent"], max(stops, last))
                           if round(pair[1] - pair[0], 2) >= args.max_silence]
    # Holding the last picture is fine, but a cut-off file looks similar, so the file has to prove it.
    held = (scan_seconds == video_seconds and video_seconds - last > HELD_END
            and picture_length(tools["ffprobe"], video, stream) >= video_seconds - HELD_END)
    if scan_seconds < video_seconds or black and black[1] <= video_seconds * 0.75:
        black = None  # the real ending was not seen, or the black is too long to be just an ending
    # Other formats use the original end-still seek.
    before_black = black[0] + (0 if correct_picture_start else shot_late) if black else None
    saved, failed = extract_frames(ffmpeg, video, stream, video_seconds, Path(folder),
                                   preset, last if held else None, before_black=before_black, late=late)

    moments, shot_count, covered = shot_moments(cuts, scan_seconds)
    shots = save_shots(ffmpeg, video, stream, moments, shot_late, Path(folder), preset, last if held else None)

    wanted = size[0] / size[1]
    right_shape = abs(aspect / wanted - 1) <= ASPECT_TOLERANCE

    def verdict(passed):
        return "PASS" if passed else "FAIL"

    length = verdict(args.min_duration <= seconds <= args.max_duration and stops is None)
    picture_end = late + video_seconds
    alone = round(seconds - picture_end, 2) if audio and stops is None else 0  # sound with no picture
    if length == "PASS" and alone > SOUND_TAIL:
        length = "WARN"
    tail_note = ""
    if alone > SOUND_TAIL:
        tail_note = (f", but the sound goes on for {alone:.2f}s after the picture stops" if late else
                     f", but the picture stops at {video_seconds:.2f}s and the sound goes on")
    long_note = ""
    if length == "PASS" and preset["long_video"] and seconds > preset["long_video"][0]:
        length, long_note = "NOTE", f". {preset['long_video'][1]}"
    unless_black = " outside the black scenes" if dark else ""
    bars = bars_result(samples, sample, args.bar_check, args.min_bar / 100)
    duration_data = {"seconds": round(seconds, 2), "scanned_seconds": round(scan_seconds, 2),
                     "over_limit": video_seconds > args.max_duration, "picture_stops": stops}
    if correct_picture_start:
        duration_data["picture_start"] = round(late, 2)

    results = [
        ("resolution", "Resolution", *resolution_result(width, height, right_shape, preset)),
        ("aspect_ratio", "Aspect ratio", verdict(right_shape),
         f"{aspect:.4f} (need {wanted:.4f}, which is {shape_name(size)})", {"ratio": round(aspect, 4)}),
        ("duration", "Duration", length,
         f"{seconds:.2f}s (allowed {args.min_duration:g}s to {args.max_duration:g}s)"
         + (f", but the file is damaged and its picture stops at {stops:.2f}s" if stops is not None else "")
         + tail_note
         + long_note, duration_data),
        ("black_bars", "Black bars", *bars),
        *sound_results(sound, args),
        ("cut_pacing", "Cut pacing", *pacing_result(cuts, flashes, scan_seconds, preset["limits"]["max_shot"])),
        ("black_scenes", "Black scenes", "WARN" if dark else "PASS",
         f"completely black at {describe(dark)}" if dark
         else f"no black stretch of {args.max_black:g}s or more", {"stretches": dark}),
        ("frozen_picture", "Frozen picture", "WARN" if frozen else "PASS",
         f"nothing moves at {describe(frozen)}" if frozen
         else f"no still stretch of {args.max_static:g}s or more{unless_black}", {"stretches": frozen}),
        ("glitches", "Glitches", *glitch_result(copies, times, scan_seconds, scaled(size, SMALL_SIDE)[0],
                                                bars[2].get("side", ""), broken)),
        ("key_frames", "Key frames", verdict(not failed),
         "could not save " + ", ".join(failed) if failed
         else f"{len(FRAME_NAMES)} stills and 1 safe-zone sheet saved"
         + (f" (it ends in black from {black[1]:.2f}s, so the end still is from {black[0]:.2f}s)" if black else ""),
         {"files": saved, "black_from": round(black[1], 2) if black else None,
          "shot_times": [round(at, 2) for at, _ in shots]}),
    ]
    if args.check_first_frame:
        results.append(("first_frame", "First frame", *first_frame_result(brightest, times)))
    if args.check_vfr:
        results.append(("frame_rate", "Frame rate", *frame_rate_result(ticks, scan_seconds, stream.get("time_base"))))
    checks = []
    for check_id, name, status, detail, data in results:
        checks.append({"id": check_id, "name": name, "status": status, "detail": detail,
                       "fix": fix_for(check_id, status, data, size), "data": data})
        if check_id == "aspect_ratio" and status == "FAIL":
            checks[-1]["fix"] += other_apps(aspect)
    statuses = [status for _, _, status, _, _ in results]
    return {
        "file": video.name,
        "platform": args.platform,
        "changed_settings": changed_settings(args),
        "result": next((s for s in ("FAIL", "WARN") if s in statuses), "PASS"),
        "checks": checks,
        "not_checked": not_checked(preset, len(shots), covered, shot_count, sound,
                                   scan_seconds if scan_seconds < video_seconds else None),
    }, shots


def not_checked(preset, pictures, covered, shot_count, sound, stopped_at):
    """List what a person still has to look at or listen to, so a PASS is never read as more than it is."""
    if not pictures:
        where = "The pictures could not be saved, so play the video and look"
    else:
        every = covered == shot_count
        which = "the only shot" if shot_count == 1 else f"all {shot_count} shots it found" if every else f"{covered} of the {shot_count} shots it found"
        where = (f"Look inside the coloured boxes in {SHOTS_NAME} ({pictures} picture{'' if pictures == 1 else 's'}, "
                 f"from {which}). Text that comes and goes between pictures isn't in it")
    todo = [f"Whether {preset['name']} covers any text or faces with its own buttons. {where}."]
    if sound is not None and sound["mean"] >= MUTE_DB:
        todo.append("Whether the words are clear over the music, and whether the voice sounds natural. "
                    "Listen to the whole video once.")
    if stopped_at:
        todo.append(f"Anything after {stopped_at:.2f}s, because the video is over the length limit.")
    return todo


def changed_settings(args):
    """List every limit that is not the app's normal one, so a loosened check is never hidden."""
    normal = vars(build_parser(args.platform).parse_args(["video"]))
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
    print("Not checked, so please look and listen yourself:")
    for item in report["not_checked"]:
        print(f"  - {item}")
    print(f"RESULT: {report['result']}")


def html_target(args):
    """Return where the HTML report goes, or None."""
    if not args.html and not args.report_html:
        return None
    target = Path(args.report_html) if args.report_html else Path(args.frames_dir) / HTML_NAME
    if target.suffix.lower() not in (".html", ".htm"):
        raise CannotCheck("--report-html needs a file name that ends in .html.")
    return target


def protect_inputs(videos, folders, page=None):
    """Refuse collisions across the entire run before creating or clearing any output."""
    def identity(path):
        try:
            # Resolve even missing components: mkdir could make missing/../file reach an input.
            stat = Path(path).resolve().stat()
        except (FileNotFoundError, NotADirectoryError):
            return None
        return stat.st_dev, stat.st_ino

    try:
        inputs = {identity(video) for video in videos} - {None}
        if page is not None and identity(page) in inputs:
            raise CannotCheck("the HTML report would replace the input video. Choose another report path.")
        for folder in folders:
            for name in (*STILL_NAMES, SHEET_NAME, SHOTS_NAME, HTML_NAME):
                if identity(folder / name) in inputs:
                    raise CannotCheck("the frames folder would replace the input video. Choose another --frames-dir.")
    except (OSError, RuntimeError):
        raise CannotCheck("the input and output paths could not be checked.")


def clear_page(target):
    if target is not None:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.unlink(missing_ok=True)  # An old report must never be mistaken for a new one.
        except OSError as error:
            raise CannotCheck(f"the HTML report cannot be saved ({error.strerror}).")


def small_stills(ffmpeg, folder, size):
    """Return small JPEG copies of the saved stills, for the HTML report."""
    stills = []
    width = scaled(size, SHEET_SIDE)[0]
    for number_, name in enumerate(FRAME_NAMES, 1):
        source = Path(folder) / f"shorts-qa-{number_}-{name}.jpg"
        if was_saved(source):
            result = run([ffmpeg, "-v", "error", "-nostdin", "-i", source.name, "-vf", f"scale={width}:-2",
                          "-q:v", "4", "-f", "mjpeg", "-"], text=False, folder=Path(folder))
            stills.append((name.replace("pct", "%"), result.stdout))
    return stills


def positive(text):
    value = number(text)
    if value is None:
        raise argparse.ArgumentTypeError("must be a number above 0")
    return value


class FriendlyParser(argparse.ArgumentParser):
    """The normal message for a typing mistake is a wall of options, so keep it short and say what to try."""

    def error(self, message):
        if message.startswith("unrecognized arguments") and not re.search(r": .*-", message):
            message += '. If a file name has spaces, put quotes around it, like "my video.mp4"'
        self.exit(2, f"ERROR: {message}.\nTo see every option, add --help.\n")


def announce_replacing(args):
    """Say so when this run writes to a folder that already holds a report."""
    top = Path(args.frames_dir)
    if args.batch:
        folders = [top / name for name in os.listdir(args.batch)]
    else:
        folders = [top / "old", top / "new"] if args.diff else [top]
    if any((folder / name).is_file() for folder in folders for name in (SHEET_NAME, HTML_NAME)):
        print(f"Replacing the results of an earlier run in the folder '{Path(args.frames_dir).name}'. "
              "To keep both next time, add --frames-dir and a new folder name.", file=sys.stderr)


def build_parser(platform="shorts"):
    """The app decides the normal limits, and any limit the user types still wins."""
    limits = presets.load()[platform]["limits"]
    parser = FriendlyParser(description="Check a video on this computer before you post it.",
                            usage="%(prog)s VIDEO [options]\n       %(prog)s --batch FOLDER [options]\n"
                                  "       %(prog)s --diff OLD NEW [options]")
    parser.add_argument("video", nargs="?", help="video file to check (never modified)")
    parser.add_argument("--batch", metavar="FOLDER", help="check every video directly inside this folder")
    parser.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"), help="compare two versions of a video")
    parser.add_argument("--frames-dir", default="shorts-qa-frames",
                        help="where to save key frames (default: %(default)s)")
    parser.add_argument("--min-duration", type=positive, default=limits["min_duration"], metavar="SEC",
                        help="shortest allowed length (default: %(default)s)")
    parser.add_argument("--max-duration", type=positive, default=limits["max_duration"], metavar="SEC",
                        help="longest allowed length (default: %(default)s)")
    parser.add_argument("--max-silence", type=positive, default=limits["max_silence"], metavar="SEC",
                        help="warn about silent gaps this long (default: %(default)s)")
    parser.add_argument("--max-static", type=positive, default=limits["max_static"], metavar="SEC",
                        help="warn if the picture freezes this long (default: %(default)s)")
    parser.add_argument("--max-black", type=positive, default=limits["max_black"], metavar="SEC",
                        help="warn if the picture is completely black this long. An ending may be twice as long, "
                             "and an opening only half as long (default: %(default)s)")
    parser.add_argument("--platform", choices=sorted(presets.load()), default="shorts",
                        help="where you will post it. Sets the safe zones, and for some the video shape "
                             "and the limits above (default: %(default)s)")
    parser.add_argument("--html", action="store_true",
                        help=f"also save {HTML_NAME} in the frames folder")
    parser.add_argument("--report-html", metavar="FILE.html", help="save the HTML report here instead")
    parser.add_argument("--allow-silent", action="store_true",
                        help="accept a video with no audio track, or a very quiet or mute one")
    parser.add_argument("--bar-check", choices=("auto", "strict", "off"), default="auto",
                        help="auto: only warn when dark edges might be a dark scene; "
                             "strict: fail those too; off: skip the check (default: %(default)s)")
    parser.add_argument("--check-first-frame", action="store_true",
                        help="warn if the first decoded picture is black")
    parser.add_argument("--check-vfr", action="store_true",
                        help="warn if decoded pictures have variable frame timing")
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
    must_open(args.video)
    page = html_target(args)
    protect_inputs([args.video], [Path(args.frames_dir)], page)
    announce_replacing(args)
    clear_page(page)
    report, shots = check(args.video, args.frames_dir, args)
    if page:
        save_page(page, single_page(report, args.frames_dir, shots))
    return report, print_report, page


def single_page(report, folder, shots):
    preset = presets.load()[report["platform"]]
    stills = small_stills(find_tools()["ffmpeg"], folder, preset["size"])
    return html_report.video_page(report, stills, preset, presets.ZONE_COLORS, shots)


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
    page = html_target(args)
    folders = {video: Path(args.frames_dir) / video.name for video in videos}
    protect_inputs(videos, folders.values(), page)
    announce_replacing(args)
    clear_page(page)

    def check_one(video):
        folder = folders[video]  # its own folder, so pictures never mix
        try:
            report, shots = check(video, folder, args)
            if page:
                save_page(folder / HTML_NAME, single_page(report, folder, shots))
            return report
        except CannotCheck as problem:  # one bad file must not stop the rest
            return {"result": "ERROR", "error": str(problem)}

    report = compare.batch(videos, check_one)
    report.update(platform=args.platform, changed_settings=changed_settings(args))
    if page:
        try:
            link_folder = Path(os.path.relpath(args.frames_dir or ".", page.parent)).as_posix()
        except ValueError:  # Windows cannot make a relative path across drives.
            link_folder = None
        save_page(page, html_report.batch_page(report, HTML_NAME, link_folder))
    return report, compare.print_batch, page


def run_diff(args):
    find_tools()
    try:
        must_open(args.diff[1])
    except CannotCheck as problem:
        raise CannotCheck(f"new video: {problem}")
    folders = [Path(args.frames_dir) / label for label in ("old", "new")]
    protect_inputs(args.diff, folders)
    announce_replacing(args)
    reports = []
    for label, video, folder in zip(("old", "new"), args.diff, folders):
        try:
            reports.append(check(video, folder, args)[0])
        except CannotCheck as problem:
            if label == "new":
                raise CannotCheck(f"new video: {problem}")
            reports.append({"file": Path(video).name, "result": "ERROR", "error": str(problem)})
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
    words = protect_names(sys.argv[1:], parser)
    args = parser.parse_args(words)
    parser = build_parser(args.platform)  # read the words again, now that the app's own limits are known
    args = parser.parse_args(words)
    if sum(bool(mode) for mode in (args.video, args.batch, args.diff)) != 1:
        parser.error("give one video, or --batch FOLDER, or --diff OLD NEW. For example: python3 scripts/check_short.py "
                     "my-video.mp4 --html. In most terminals you can drag the video into the window to fill in its place")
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
