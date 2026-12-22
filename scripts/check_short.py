#!/usr/bin/env python3
"""Check a vertical short-form video locally, with no AI and no network.

Usage: python3 check_short.py VIDEO [--json] [--frames-dir DIR] [--allow-silent]
           [--min-duration SEC] [--max-duration SEC] [--max-silence SEC] [--max-static SEC]

Exit codes: 0 = PASS or WARN, 1 = FAIL, 2 = could not check.
Needs Python 3.9+ and ffmpeg (which includes ffprobe).
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

WIDTH, HEIGHT = 1080, 1920
ASPECT_TOLERANCE = 0.01  # 1 percent
TIMEOUT_SECONDS = 600
FRAME_NAMES = ("start", "25pct", "50pct", "75pct", "end")
SHEET_NAME = "shorts-qa-contact-sheet.png"

# Limits below are this project's starting points, not platform rules.
MIN_BAR = 0.03          # ignore dark edges thinner than 3 percent of the picture
BAR_FAIL_SHARE = 0.5    # bars in over half the frames = FAIL
BAR_WARN_SHARE = 0.1    # bars in over a tenth of the frames = WARN
CUT_SCORE = 0.2         # how different two frames must be to count as a cut (0 to 1)
FREEZE_NOISE = 0.003    # differences smaller than this count as "nothing moved"
TARGET_SHOT = (1.5, 3.0)
SILENCE_DB = -40        # quieter than this counts as silence
MUTE_DB = -45           # a track with a lower average is effectively mute
CLIP_DB = -0.05         # peaks at (or rounding to) 0 dB may be distorted

# Areas app buttons and captions often cover: x, y, width, height as shares of the picture.
SAFE_ZONES = (("red", 0.84, 0.40, 0.16, 0.35), ("orange", 0.0, 0.75, 1.0, 0.25))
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


def run(command):
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, errors="replace", timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise CannotCheck(f"{Path(command[0]).name} took longer than {TIMEOUT_SECONDS} seconds.")


def probe(ffprobe, video):
    result = run([ffprobe, "-v", "error", *LOCAL_ONLY, "-show_format", "-show_streams",
                  "-of", "json", "-i", str(video)])
    if result.returncode != 0:
        raise CannotCheck(f"ffprobe could not read '{video.name}'. Is it a complete video file?")
    return json.loads(result.stdout)


def main_video_stream(info):
    """Return the first real video stream, ignoring embedded cover art."""
    for stream in info.get("streams", []):
        is_cover = stream.get("disposition", {}).get("attached_pic")
        if stream.get("codec_type") == "video" and not is_cover:
            return stream
    raise CannotCheck("the file has no video in it.")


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

    rotation = stream.get("tags", {}).get("rotate", 0)
    for item in stream.get("side_data_list", []):
        rotation = item.get("rotation", rotation)
    if round(float(rotation)) % 180 == 90:
        width, height, aspect = height, width, 1 / aspect
    return width, height, aspect


def extract_frames(ffmpeg, video, stream, seconds, folder):
    """Save five stills plus the safe-zone sheet. Return (saved names, failed names)."""
    targets = [folder / f"shorts-qa-{i}-{name}.jpg" for i, name in enumerate(FRAME_NAMES, 1)]
    sheet = folder / SHEET_NAME
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for target in [*targets, sheet]:  # Old pictures must never be mistaken for new ones.
            target.unlink(missing_ok=True)
    except OSError as error:
        raise CannotCheck(f"the frames folder cannot be used ({error.strerror}).")

    # The last picture can sit a little before the reported end, so step back if needed.
    end_times = [max(0, seconds - back) for back in (0.1, 0.5, 1.0)]
    times = [[0], [seconds * 0.25], [seconds * 0.5], [seconds * 0.75], end_times]
    for target, options in zip(targets, times):
        for at in options:
            run([ffmpeg, "-v", "error", "-nostdin", "-y", *LOCAL_ONLY,
                 "-ss", f"{at:.3f}", "-i", str(video), "-map", f"0:{stream['index']}",
                 "-frames:v", "1", "-q:v", "3", "-update", "1", str(target)])
            if was_saved(target):
                break
    if all(was_saved(target) for target in targets):
        make_sheet(ffmpeg, targets, sheet)
    names = {True: [], False: []}
    for target in [*targets, sheet]:
        names[was_saved(target)].append(target.name)
    return names[True], names[False]


def was_saved(path):
    # ffmpeg can report success without writing a picture, so look at the file itself.
    return path.is_file() and path.stat().st_size > 0


def make_sheet(ffmpeg, frames, sheet):
    """Put the frames side by side with the commonly covered areas tinted."""
    boxes = ",".join(f"drawbox=x=iw*{x}:y=ih*{y}:w=iw*{w}:h=ih*{h}:color={color}@{alpha}:t={edge}"
                     for color, x, y, w, h in SAFE_ZONES for alpha, edge in ((0.3, "fill"), (1, 3)))
    chains = [f"[{i}:v]scale=360:640:force_original_aspect_ratio=decrease,"
              f"pad=360:640:-1:-1:gray,setsar=1,format=rgb24,{boxes},pad=372:652:6:6:white[f{i}]"
              for i in range(len(frames))]
    joined = "".join(f"[f{i}]" for i in range(len(frames)))
    inputs = [part for frame in frames for part in ("-i", str(frame))]
    run([ffmpeg, "-v", "error", "-nostdin", "-y", *inputs, "-filter_complex",
         ";".join(chains) + f";{joined}hstack=inputs={len(frames)}",
         "-frames:v", "1", "-update", "1", str(sheet)])


def scan_picture(ffmpeg, video, stream, seconds, max_static):
    """Watch the whole picture once. Return bar sizes, cut times and frozen stretches."""
    filters = ("setpts=PTS-STARTPTS,scale=270:480,format=yuv420p,"
               "cropdetect=limit=24:round=2:reset=1,"
               f"freezedetect=n={FREEZE_NOISE}:d={max_static},"
               "select='gte(scene,0)',metadata=print:file=-")
    result = run([ffmpeg, "-v", "error", "-nostdin", *LOCAL_ONLY, "-t", f"{seconds:.3f}",
                  "-i", str(video), "-map", f"0:{stream['index']}", "-vf", filters,
                  "-f", "null", "-"])
    frames, cuts, frozen, at = [], [], [], 0.0
    for line in result.stdout.splitlines():
        if line.startswith("frame:"):
            at = float(line.rsplit("pts_time:", 1)[1])
            frames.append({})
            continue
        key, _, value = line.partition("=")
        name = key.rsplit(".", 1)[-1]
        if key.startswith("lavfi.cropdetect."):
            frames[-1][name] = float(value)
        elif name == "scene_score" and float(value) >= CUT_SCORE:
            cuts.append(round(at, 2))
        elif name == "freeze_start":
            frozen.append([float(value), seconds])  # stays open if it lasts to the end
        elif name == "freeze_end" and frozen:
            frozen[-1][1] = float(value)
    measured = [frame for frame in frames if "w" in frame]
    if result.returncode != 0 or not measured:
        raise CannotCheck("ffmpeg could not scan the picture. The file may be damaged.")
    return measured, cuts, gaps(frozen, seconds)


def scan_sound(ffmpeg, video, stream, seconds, max_silence):
    """Listen to the whole track once. Return (mean dB, peak dB, silent gaps)."""
    # Padding to the picture's length means a track that starts late or ends early counts as silence.
    filters = (f"volumedetect,aresample=async=1:first_pts=0,apad=whole_dur={seconds:.3f},"
               f"silencedetect=noise={SILENCE_DB}dB:d={max_silence}")
    result = run([ffmpeg, "-hide_banner", "-nostats", "-nostdin", *LOCAL_ONLY,
                  "-t", f"{seconds:.3f}", "-i", str(video), "-map", f"0:{stream['index']}",
                  "-af", filters, "-f", "null", "-"])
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


def bars_result(frames):
    """Judge black bars from the picture area found in each frame."""
    lit = [f for f in frames if f["w"] > 0 and f["h"] > 0]  # fully black frames have no area
    if not lit:
        return "FAIL", "the picture is black all the way through", {"share_of_frames": 1.0}
    worst = (0, "", 0, 0)
    for label, low, high, size in (("top and bottom", "y1", "y2", 480), ("left and right", "x1", "x2", 270)):
        sides = [(f[low] / size, (size - 1 - f[high]) / size) for f in lit]
        always = tuple(min(side) for side in zip(*sides))  # dark in every single frame
        if min(always) >= MIN_BAR:
            found = (1.0, label, *always)
        else:  # Bars hold still; dark scenes wander. So count the most common position.
            steady = Counter((round(a, 2), round(b, 2)) for a, b in sides if min(a, b) >= MIN_BAR)
            if not steady:
                continue
            spot, count = steady.most_common(1)[0]
            found = (count / len(lit), label, *spot)
        worst = max(worst, found)
    share, label, first, second = worst
    data = {"share_of_frames": round(share, 2), "covered": round(first + second, 2)}
    if share <= BAR_WARN_SHARE:
        return "PASS", "no steady black bars found", {"share_of_frames": 0.0, "covered": 0.0}
    detail = f"{label}, covering {first + second:.0%} of the picture in {share:.0%} of frames"
    return "FAIL" if share > BAR_FAIL_SHARE else "WARN", detail, data


def pacing_result(cuts, seconds, max_static):
    average = seconds / (len(cuts) + 1)
    low, high = TARGET_SHOT
    detail = (f"about {average:.1f}s per shot, {len(cuts)} cut{'' if len(cuts) == 1 else 's'} "
              f"found (target {low:g}s to {high:g}s)")
    return ("WARN" if average > max_static else "PASS"), detail, {
        "average_shot_seconds": round(average, 2), "cuts": cuts}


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


def check(args):
    """Return the report as a dictionary."""
    tools = {name: shutil.which(name) for name in ("ffmpeg", "ffprobe")}
    missing = [name for name, path in tools.items() if not path]
    if missing:
        raise CannotCheck(f"{' and '.join(missing)} not found. Install ffmpeg "
                          "(https://ffmpeg.org/download.html), then run this again.")
    ffmpeg = tools["ffmpeg"]
    video = Path(args.video)
    if not video.is_file():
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
    frames, cuts, frozen = scan_picture(ffmpeg, video, stream, scan_seconds, args.max_static)
    audio = next((s for s in info["streams"] if s.get("codec_type") == "audio"), None)
    sound = scan_sound(ffmpeg, video, audio, scan_seconds, args.max_silence) if audio else None
    saved, failed = extract_frames(ffmpeg, video, stream, video_seconds, Path(args.frames_dir))

    def verdict(passed):
        return "PASS" if passed else "FAIL"

    results = [
        ("resolution", "Resolution", verdict((width, height) == (WIDTH, HEIGHT)),
         f"{width}x{height} (need {WIDTH}x{HEIGHT})", {"width": width, "height": height}),
        ("aspect_ratio", "Aspect ratio",
         verdict(abs(aspect / (WIDTH / HEIGHT) - 1) <= ASPECT_TOLERANCE),
         f"{aspect:.4f} (need {WIDTH / HEIGHT:.4f}, which is 9:16)", {"ratio": round(aspect, 4)}),
        ("duration", "Duration", verdict(args.min_duration <= seconds <= args.max_duration),
         f"{seconds:.2f}s (allowed {args.min_duration:g}s to {args.max_duration:g}s)",
         {"seconds": round(seconds, 2)}),
        ("black_bars", "Black bars", *bars_result(frames)),
        *sound_results(sound, args),
        ("cut_pacing", "Cut pacing", *pacing_result(cuts, scan_seconds, args.max_static)),
        ("frozen_picture", "Frozen picture", "WARN" if frozen else "PASS",
         f"nothing moves at {describe(frozen)}" if frozen
         else f"no still stretch of {args.max_static:g}s or more", {"stretches": frozen}),
        ("key_frames", "Key frames", verdict(not failed),
         "could not save " + ", ".join(failed) if failed
         else f"{len(FRAME_NAMES)} stills and 1 safe-zone sheet saved", {"files": saved}),
    ]
    statuses = [status for _, _, status, _, _ in results]
    return {
        "file": video.name,
        "result": next((s for s in ("FAIL", "WARN") if s in statuses), "PASS"),
        "checks": [dict(zip(("id", "name", "status", "detail", "data"), row)) for row in results],
    }


def print_report(report):
    print(f"shorts-qa report: {report['file']}")
    for item in report["checks"]:
        print(f"[{item['status']}] {item['name']}: {item['detail']}")
    print(f"RESULT: {report['result']}")


def positive(text):
    value = number(text)
    if value is None:
        raise argparse.ArgumentTypeError("must be a number above 0")
    return value


def main():
    parser = argparse.ArgumentParser(description="Check a vertical short-form video locally.")
    parser.add_argument("video", help="video file to check (never modified)")
    parser.add_argument("--frames-dir", default="shorts-qa-frames",
                        help="where to save key frames (default: %(default)s)")
    parser.add_argument("--min-duration", type=positive, default=3, metavar="SEC",
                        help="shortest allowed length (default: %(default)s)")
    parser.add_argument("--max-duration", type=positive, default=180, metavar="SEC",
                        help="longest allowed length (default: %(default)s)")
    parser.add_argument("--max-silence", type=positive, default=0.8, metavar="SEC",
                        help="warn about silent gaps this long (default: %(default)s)")
    parser.add_argument("--max-static", type=positive, default=4.0, metavar="SEC",
                        help="warn if the picture freezes, or shots average, this long (default: %(default)s)")
    parser.add_argument("--allow-silent", action="store_true",
                        help="accept a video with no audio track or an effectively mute one")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args()
    if args.min_duration > args.max_duration:
        parser.error("--min-duration cannot be larger than --max-duration")
    try:
        report = check(args)
    except CannotCheck as problem:
        if args.json:
            print(json.dumps({"file": Path(args.video).name, "result": "ERROR", "error": str(problem)}))
        else:
            print(f"ERROR: {problem}", file=sys.stderr)
            print("RESULT: COULD NOT CHECK", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_report(report)
    return 1 if report["result"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
