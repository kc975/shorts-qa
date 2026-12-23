"""Load the app presets in platforms/. Each JSON file there is one app, and its file name is the --platform name."""
import functools
import json
import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "platforms"
ZONE_COLORS = {"buttons": "red", "caption": "orange", "top": "dodgerblue"}
FIELDS = {"name", "source", "zones"}
SIDES = ("x", "y", "width", "height")


class BadPreset(Exception):
    """A preset file is missing or has a mistake in it."""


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
    if not width or not height:
        raise ValueError(f"zone '{zone}' has no size")
    if x + width > 1.000001 or y + height > 1.000001:  # leaves room for rounding, as in 0.7 + 0.3
        raise ValueError(f"zone '{zone}' goes past the edge of the picture")
    return x, y, width, height


def read(path):
    """Return {"name", "source", "zones"} from one file, or raise ValueError."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", path.stem):
        raise ValueError("the file name may only use lowercase letters, numbers and single hyphens")
    try:
        preset = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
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
    for path in sorted(folder.glob("*.json")):
        if path.name.startswith("."):  # hidden files that macOS can leave behind
            continue
        try:
            presets[path.stem] = read(path)
        except (OSError, ValueError) as problem:
            raise BadPreset(f"platforms/{path.name}: {problem}.")
    if not presets:
        raise BadPreset("the platforms folder is missing or empty. Copy the whole shorts-qa folder again.")
    return presets
