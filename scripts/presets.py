"""Load the app presets in platforms/. Each JSON file there is one app, and its file name is the --platform name."""
import functools
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
# pip puts the presets next to this file. In the skill folder they are one level up.
FOLDER = HERE / "platforms" if (HERE / "platforms").is_dir() else HERE.parent / "platforms"
ZONE_COLORS = {"buttons": "red", "caption": "orange", "top": "dodgerblue"}
FIELDS = {"name", "source", "zones"}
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


def read(path):
    """Return {"name", "source", "zones"} from one file, or raise ValueError."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*\.json", path.name):
        raise ValueError("the file name may only use lowercase letters, numbers and single hyphens before .json")
    try:
        preset = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=no_repeats)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"this is not valid JSON ({error})")
    if not isinstance(preset, dict) or set(preset) != FIELDS:
        raise ValueError(f"it needs exactly these fields: {', '.join(sorted(FIELDS))}")
    for field in ("name", "source"):
        if not isinstance(preset[field], str) or not preset[field].strip():
            raise ValueError(f"'{field}' must be text")
    if not isinstance(preset["zones"], dict) or not preset["zones"]:
        raise ValueError("'zones' needs at least one zone")
    return {**preset, "zones": {zone: read_box(zone, box) for zone, box in preset["zones"].items()}}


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
