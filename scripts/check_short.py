#!/usr/bin/env python3
"""Check a vertical short-form video locally, with no AI and no network.

Usage: python3 check_short.py VIDEO [--frames-dir DIR] [--allow-silent]
                              [--min-duration SEC] [--max-duration SEC]

Exit codes: 0 = PASS, 1 = FAIL, 2 = could not check.
Needs Python 3.9+ and ffmpeg (which includes ffprobe).
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

WIDTH, HEIGHT = 1080, 1920
ASPECT_TOLERANCE = 0.01  # 1 percent
TIMEOUT_SECONDS = 120
FRAME_NAMES = ("start", "25pct", "50pct", "75pct", "end")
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
    """Save five stills and return the names of any that failed."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        targets = [folder / f"shorts-qa-{i}-{name}.jpg" for i, name in enumerate(FRAME_NAMES, 1)]
        for target in targets:  # Old frames must never be mistaken for new ones.
            target.unlink(missing_ok=True)
    except OSError as error:
        raise CannotCheck(f"the frames folder cannot be used ({error.strerror}).")

    # The last picture can sit a little before the reported end, so step back if needed.
    end_times = [max(0, seconds - back) for back in (0.1, 0.5, 1.0)]
    times = [[0], [seconds * 0.25], [seconds * 0.5], [seconds * 0.75], end_times]
    failed = []
    for target, options in zip(targets, times):
        for at in options:
            result = run([ffmpeg, "-v", "error", "-nostdin", "-y", *LOCAL_ONLY,
                          "-ss", f"{at:.3f}", "-i", str(video), "-map", f"0:{stream['index']}",
                          "-frames:v", "1", "-q:v", "3", "-update", "1", str(target)])
            # ffmpeg can report success without writing a picture, so look for the file.
            if result.returncode == 0 and target.is_file() and target.stat().st_size > 0:
                break
        else:
            failed.append(target.name)
    return failed


def check(args):
    tools = {name: shutil.which(name) for name in ("ffmpeg", "ffprobe")}
    missing = [name for name, path in tools.items() if not path]
    if missing:
        raise CannotCheck(f"{' and '.join(missing)} not found. Install ffmpeg "
                          "(https://ffmpeg.org/download.html), then run this again.")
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
    has_audio = any(s.get("codec_type") == "audio" for s in info["streams"])
    failed = extract_frames(tools["ffmpeg"], video, stream, video_seconds, Path(args.frames_dir))

    if has_audio:
        audio_detail = "audio track found (loudness not checked)"
    else:
        audio_detail = "no audio track" + (" (allowed by --allow-silent)" if args.allow_silent else "")
    results = [
        ("Resolution", (width, height) == (WIDTH, HEIGHT),
         f"{width}x{height} (need {WIDTH}x{HEIGHT})"),
        ("Aspect ratio", abs(aspect / (WIDTH / HEIGHT) - 1) <= ASPECT_TOLERANCE,
         f"{aspect:.4f} (need {WIDTH / HEIGHT:.4f}, which is 9:16)"),
        ("Duration", args.min_duration <= seconds <= args.max_duration,
         f"{seconds:.2f}s (allowed {args.min_duration:g}s to {args.max_duration:g}s)"),
        ("Audio track", has_audio or args.allow_silent, audio_detail),
        ("Key frames", not failed,
         "could not save " + ", ".join(failed) if failed else f"{len(FRAME_NAMES)} saved"),
    ]
    print(f"shorts-qa report: {video.name}")
    for name, passed, detail in results:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}")
    passed = all(ok for _, ok, _ in results)
    print(f"RESULT: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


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
    parser.add_argument("--allow-silent", action="store_true",
                        help="do not fail a video that has no audio track")
    args = parser.parse_args()
    if args.min_duration > args.max_duration:
        parser.error("--min-duration cannot be larger than --max-duration")
    try:
        return check(args)
    except CannotCheck as problem:
        print(f"ERROR: {problem}", file=sys.stderr)
        print("RESULT: COULD NOT CHECK", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
