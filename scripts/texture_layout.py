"""Shared allowlist for the application texture package and staging upload."""

import filecmp
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "texture_generator"))
from frames import FRAMES, frame_key, texture_key
from recent_schedule import map_years, recent_years, pliocene_years

CONTINENTS = ("textures/continents_color_id", "textures/continents_outlines")
SURFACE = "textures/surface"
DEEP_SURFACE = f"{SURFACE}/deep_time"
RECENT = f"{SURFACE}/recent"
DIFFUSE_MAPS = ("textures/topography", "textures/temperature", "textures/rainfall")
BORDERS = "textures/borders"
EVENTS = "textures/events"
TIERS = {"high": (4, 2), "medium": (2, 1), "low": (1, 1)}


def install(source, dest):
    """Replace one validated runtime file atomically, leaving identical files alone."""
    if dest.exists() and filecmp.cmp(source, dest, shallow=False):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        shutil.copyfile(source, temp)
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
    return True


def surface_files(root, frame):
    for tier, (size, rough) in TIERS.items():
        for channel in ("diffuse", "normal", "roughness"):
            k = rough if channel == "roughness" else size
            mode = "L" if channel == "roughness" else "RGB"
            yield f"{root}/{tier}/earth_{channel}_{k}k_{frame}.jpg", ("JPEG", mode, k * 1024)


def staged_surfaces(age):
    """Map private timeline/study exports to their public destinations."""
    row = FRAMES[age]
    key = texture_key(row)
    group = RECENT if row.get("detailOnly") else DEEP_SURFACE
    sources = surface_files("textures", row["index"])
    for (source, spec), (path, _) in zip(sources, surface_files(group, key), strict=True):
        yield source, path, spec


def continent_files(frame, period="deep_time"):
    """All quality settings share the 2K continent maps."""
    for folder, channel in zip(CONTINENTS, ("id", "outline")):
        yield f"{folder}/{period}/medium/earth_continent_{channel}_2k_{frame}.png", ("PNG", "RGBA", 2048)


def diffuse_files(folder, frame):
    for tier, (size, _) in TIERS.items():
        yield f"{folder}/{tier}/earth_diffuse_{size}k_{frame}.jpg", ("JPEG", "RGB", size * 1024)


def pliocene_files(year):
    key = f"{year}bp"
    yield from surface_files(RECENT, key)
    for mode in ("temperature", "rainfall"):
        yield from diffuse_files(f"textures/{mode}/recent", key)


def frame_files(key):
    """All 23 assets for one full reconstruction, including its own borders."""
    period = "recent" if str(key).endswith("bp") else "deep_time"
    yield from surface_files(f"{SURFACE}/{period}", key)
    for folder in DIFFUSE_MAPS:
        yield from diffuse_files(f"{folder}/{period}", key)
    for tier, (size, _) in TIERS.items():
        yield f"{BORDERS}/{period}/{tier}/earth_borders_{size}k_{key}.png", ("PNG", "RGBA", size * 1024)
    yield from continent_files(key, period)


def texture_layout(frames=None):
    """Map each site-relative key to (format, pixel mode, width)."""
    rows = FRAMES.values() if frames is None else tuple(frames)
    files = {}
    if frames is None:
        # Cropped distance fields shared across all three quality tiers.
        for age in (67, 66, 65):
            frame = frame_key(age)
            files[f"{EVENTS}/deccan-traps/basalt_{frame}.png"] = ("PNG", "L", 896)
            if age != 67:
                files[f"{EVENTS}/chicxulub/crater_{frame}.png"] = ("PNG", "L", 448)
        for age in (252, 251, 250):
            frame = frame_key(age)
            files[f"{EVENTS}/siberian-traps/basalt_{frame}.png"] = ("PNG", "L", 832)
        for frame in (frame_key(5.5), frame_key(5)):
            files[f"{EVENTS}/messinian/basin_{frame}.png"] = ("PNG", "L", 1152)
        files[f"{EVENTS}/bering/shelf_{frame_key(.021)}.png"] = ("PNG", "L", 1280)
        for year in pliocene_years():
            files.update(pliocene_files(year))
        for year in recent_years():
            if 10000 <= year <= 21000:
                files[f"{EVENTS}/bering/shelf_{year}bp.png"] = ("PNG", "L", 1280)
            files.update(surface_files(RECENT, f"{year:05d}bp"))
            files.update(continent_files(f"{year:05d}bp", "recent"))
        for mode, years in map_years().items():
            for year in years:
                files.update(diffuse_files(f"textures/{mode}/recent", f"{year:05d}bp"))
    for row in rows:
        for path, spec in frame_files(texture_key(row)):
            if path in files:
                raise ValueError(f"Duplicate texture destination: {path}")
            files[path] = spec
    return files
