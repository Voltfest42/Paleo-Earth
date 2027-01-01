"""One chronological schedule for the browser, generators and staging package."""
import json
import math
from pathlib import Path


def schedule(rows):
    by_age = {}
    indices = set()
    for row in rows:
        age, index = row["ma"], row["index"]
        if (type(age) not in (int, float) or not math.isfinite(age) or age <= max(by_age, default=-1)
                or type(index) is not int or index < 1 or index in indices):
            raise ValueError(f"Invalid frame, duplicate ID or unsorted age: {row}")
        if row.get("source") not in ("paleodem", "lgm", "gplates"):
            raise ValueError(f"Unknown reconstruction source: {row}")
        if not isinstance(row.get("exactOnly", False), bool) or (
                row.get("exactOnly") and age in (0, 540)):
            raise ValueError(f"Invalid exact date: {row}")
        if row["source"] in ("lgm", "gplates") and not row.get("exactOnly"):
            raise ValueError(f"Expected an exact date for this reconstruction: {row}")
        if "detailOnly" in row and (row["detailOnly"] is not True or not row.get("exactOnly")
                                    or not 5 < age < 6):
            raise ValueError(f"Invalid Last 6 Ma detail: {row}")
        if row["source"] == "lgm" and (age != .021 or not row.get("event")):
            raise ValueError("The LGM provider is specific to the 21 ka event")
        if "borderSource" in row and row["borderSource"] not in indices:
            raise ValueError("Unknown political reference frame")
        indices.add(index)
        by_age[age] = row
    if not by_age or min(by_age) != 0 or max(by_age) != 540:
        raise ValueError("The manifest must cover 0 to 540 Ma")
    return by_age


FRAMES = schedule(json.loads((Path(__file__).resolve().parents[1] / "data/frames.json").read_text()))
AGES = tuple(FRAMES)
# GPlates frames use build_reconstruction.py, with separate masters and validation.
BASE_AGES = tuple(age for age in AGES if FRAMES[age]["source"] != "gplates")


def frame_id(age):
    return FRAMES[age]["index"]


def texture_key(row):
    """Public suffix for a manifest row. Source archives keep their numeric IDs."""
    age = row["ma"]
    if row.get("detailOnly"):
        return f"{round(age * 1_000_000):05d}bp"
    whole, _, fraction = str(age).partition(".")
    fraction = fraction.rstrip("0")
    return whole.zfill(3) + ("." + fraction if fraction else "") + "ma"


def frame_key(age):
    return texture_key(FRAMES[age])


def parse_age(value):
    age = float(value)
    return FRAMES[age]["ma"] if age in FRAMES else age
