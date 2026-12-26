"""Load the app presets in platforms/. Each JSON file there is one app, and its file name is the --platform name."""
import functools
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
# pip puts the presets next to this file. In the skill folder they are one level up.
FOLDER = HERE / "platforms" if (HERE / "platforms").is_dir() else HERE.parent / "platforms"
ZONE_COLORS = {"buttons": "red", "caption": "orange", "top": "dodgerblue", "controls": "mediumpurple"}
NEEDED = ("name", "source", "zones")
OPTIONAL = ("size", "larger_ok", "limits", "long_video")
SIZE = {"width": 1080, "height": 1920}  # used by every preset that does not set its own
SIZE_RANGE = (240, 8192)
# Used for every limit a preset does not set. Starting points, not platform rules.
LIMITS = {"min_duration": 3, "max_duration": 180, "max_silence": 0.8, "max_static": 4.0, "max_black": 1.0, "max_shot": 3.0}
SIDES = ("x", "y", "width", "height")
MIN_SIDE = 0.01  # ffmpeg can turn a thinner box into a full-width one


class BadPreset(Exception):
    """A preset file is missing or has a mistake in it."""


def no_repeats(pairs):
    """Build a dictionary, but refuse a repeated key. JSON would quietly keep only the last one."""
    keys = [key for key, _ in pairs]
    for key in keys:
        if keys.count(key) > 1:
            raise ValueError(f"'{key}' appears twice in the same place")
    return dict(pairs)


def read_box(zone, box):
    """Return (x, y, width, height), or raise ValueError."""
    if zone not in ZONE_COLORS:
        raise ValueError(f"unknown zone '{zone}'. Use {', '.join(ZONE_COLORS)}")
    if not isinstance(box, dict) or set(box) != set(SIDES):
        raise ValueError(f"zone '{zone}' needs exactly {', '.join(SIDES)}")
    for side in SIDES:
        if type(box[side]) not in (int, float) or not 0 <= box[side] <= 1:
            raise ValueError(f"'{side}' in zone '{zone}' must be a number from 0 to 1, such as 0.25 for 25%")
    x, y, width, height = (box[side] for side in SIDES)
    if width < MIN_SIDE or height < MIN_SIDE:
        raise ValueError(f"zone '{zone}' is too thin. Its width and height must be at least {MIN_SIDE}")
    if x + width > 1.000001 or y + height > 1.000001:  # leaves room for rounding, as in 0.7 + 0.3
        raise ValueError(f"zone '{zone}' goes past the edge of the picture")
    return x, y, width, height


def read_size(size):
    """Return (width, height), or raise ValueError."""
    low, high = SIZE_RANGE
    if (not isinstance(size, dict) or set(size) != set(SIZE)
            or any(type(side) is not int or side % 2 or not low <= side <= high for side in size.values())):
        raise ValueError(f"'size' needs exactly width and height, as even whole numbers from {low} to {high}")
    return size["width"], size["height"]


def read_limits(limits):
    """Return every limit, using the normal one where the preset does not set its own, or raise ValueError."""
    if not isinstance(limits, dict) or not set(limits) <= set(LIMITS):
        raise ValueError(f"'limits' can only have {', '.join(LIMITS)}")
    for name, value in limits.items():
        if type(value) not in (int, float) or not 0 < value < float("inf"):
            raise ValueError(f"'{name}' in 'limits' must be a number of seconds above 0")
    limits = {**LIMITS, **limits}
    if limits["min_duration"] > limits["max_duration"]:
        raise ValueError("'min_duration' cannot be larger than 'max_duration'")
    return limits


def read_long_video(long_video, limits):
    """Return (seconds, note) for videos that are allowed but longer than the app likes, or None, or raise ValueError."""
    if long_video is None:
        return None
    if not isinstance(long_video, dict) or set(long_video) != {"over", "note"}:
        raise ValueError("'long_video' needs exactly over and note")
    over, note = long_video["over"], long_video["note"]
    if type(over) not in (int, float) or not 0 < over < limits["max_duration"]:
        raise ValueError("'over' in 'long_video' must be a number of seconds below 'max_duration'")
    if not isinstance(note, str) or not note.strip():
        raise ValueError("'note' in 'long_video' must be text")
    return over, note


def read(path):
    """Return one file as a dictionary with every field filled in, or raise ValueError."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*\.json", path.name):
        raise ValueError("the file name may only use lowercase letters, numbers and single hyphens before .json")
    try:
        preset = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=no_repeats)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"this is not valid JSON ({error})")
    if not isinstance(preset, dict) or not set(NEEDED) <= set(preset) <= {*NEEDED, *OPTIONAL}:
        raise ValueError(f"it needs these fields: {', '.join(NEEDED)}. It can also have: {', '.join(OPTIONAL)}")
    for field in ("name", "source"):
        if not isinstance(preset[field], str) or not preset[field].strip():
            raise ValueError(f"'{field}' must be text")
    if not isinstance(preset["zones"], dict) or not preset["zones"]:
        raise ValueError("'zones' needs at least one zone")
    if type(preset.get("larger_ok", False)) is not bool:
        raise ValueError("'larger_ok' must be true or false")
    limits = read_limits(preset.get("limits", {}))
    return {"name": preset["name"], "source": preset["source"],
            "zones": {zone: read_box(zone, box) for zone, box in preset["zones"].items()},
            "size": read_size(preset.get("size", SIZE)), "larger_ok": preset.get("larger_ok", False),
            "limits": limits, "long_video": read_long_video(preset.get("long_video"), limits)}


@functools.lru_cache(maxsize=None)
def load(folder=FOLDER):
    """Return {platform name: preset} for every file in the folder."""
    presets = {}
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() != ".json" or path.name.startswith("."):  # macOS can leave hidden files behind
            continue
        try:
            presets[path.stem] = read(path)
        except (OSError, ValueError) as problem:
            raise BadPreset(f"platforms/{path.name}: {problem}.")
    if not presets:
        raise BadPreset("the platforms folder is missing or empty. Copy the whole shorts-qa folder again.")
    return presets
