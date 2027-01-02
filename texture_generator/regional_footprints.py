"""Build cropped distance masks for the regional event overlay."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import earth
import messinian
import topography
from frames import FRAMES, frame_key

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "textures/events/messinian"
WIDTH = 1152
BERING = ROOT / "textures/events/bering"


def mediterranean(age):
    """Trace the affected basin, including the shelves around residual lakes."""
    group = "timeline" if age == 5 else "reconstructions"
    folder = ROOT / f"texture_generator/output/{group}/{age}Ma"
    land = cv2.imread(str(folder / "masks/land.png"), cv2.IMREAD_GRAYSCALE)
    if land is None:
        raise ValueError(f"Missing land mask at {age} Ma")
    if age in messinian.STAGES:
        meta = json.loads((folder / "bake.json").read_text(encoding="utf-8"))
        if meta["index"] != FRAMES[age]["index"] or meta["event"] != messinian.STAGES[age]:
            raise ValueError(f"Rebuild the scheduled {age} Ma shoreline")
        # Repeat the final resampling and connectivity pass in build_reconstruction.
        with np.load(folder / "geography.npz") as grid:
            bed = earth.resize(grid["elevation"], land.shape[1])
        topography.repair(bed, age)
        level = messinian.water_level(bed, messinian.STAGES[age])
        if not np.array_equal(land > 0, bed > level):
            raise ValueError("Basin and baked shorelines disagree")
    else:
        # Fence off Gibraltar only for the region search on refilled maps.
        # The globe's terrain, sea level and connection to the Atlantic stay intact.
        bed = np.where(land, 1, -1).astype(np.float32)
        messinian.close_gateway(bed)
        level = messinian.water_level(bed)
    return (level < 0).astype(np.uint8)


def distance_mask(mask, tolerance=1.6):
    """Encode signed distance at two grey levels per texel, positive inside."""
    # Keep the simplified outline and island holes of the original vector layer.
    paths, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    rings = [cv2.approxPolyDP(path, tolerance, True) for path in paths if cv2.contourArea(path) >= 48]
    inside = cv2.fillPoly(np.zeros_like(mask), rings, 1)
    if not rings or np.count_nonzero(mask != inside) > .025 * mask.sum():
        raise ValueError("Too much detail lost during simplification")
    distance = (cv2.distanceTransform(inside, cv2.DIST_L2, 5)
                - cv2.distanceTransform(1 - inside, cv2.DIST_L2, 5))
    distance -= .5 * np.sign(distance)
    smooth = cv2.GaussianBlur(distance, (5, 5), .7)
    return np.clip(np.rint(127.5 + 2 * smooth), 0, 255).astype(np.uint8)


def bering_land(view, folder):
    """Unwrap the crossing so connectivity is continuous at the date line."""
    x, y = view["origin"]
    width = view["gridWidth"]
    path = ROOT / "texture_generator/output" / folder / "masks/land.png"
    grid = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if grid is None or grid.shape != (width // 2, width):
        raise ValueError(f"Missing or misaligned 8K land mask at {path}")
    return np.ascontiguousarray(grid[y:y+640, np.arange(x, x+1280) % width] > 0, dtype=np.uint8)


def bering_point(view, lon, lat):
    x, y = view["origin"]
    scale = view["gridWidth"] / 360
    return (int((lon+180) * scale) - x) % view["gridWidth"], int((90-lat) * scale) - y


def bering_shelf(view, frame):
    """Highlight the connected shelf exposed at 21 ka and underwater today."""
    past, today = {
        frame_key(.021): ("timeline/0.021Ma", "timeline/0Ma"),
        "21000bp": ("recent/surfaces/8192/21000bp", "recent/surfaces/8192/00000bp")
    }[frame]

    # This shelf continues along the Arctic coast. Limit the illustration
    # to the crossing, using east longitudes across the antimeridian.
    bounds = [(178,72), (178.6,70.8), (178.8,69.7), (177,68), (176,65),
              (175,62), (182,58), (187,55), (194,54.1), (198,55), (201,57),
              (201,61), (202,66), (202,70), (201,72.8), (195,74), (181,74)]
    shelf = bering_land(view, past) & ~bering_land(view, today)
    window = np.array([bering_point(view, *p) for p in bounds], np.int32)
    shelf &= cv2.fillPoly(np.zeros_like(shelf), [window], 1)
    seed = bering_point(view, 191, 65.7)
    if not shelf[seed[1], seed[0]]:
        raise ValueError("Check Bering Strait registration")
    cv2.floodFill(shelf, None, seed, 2, flags=8)
    return (shelf == 2).astype(np.uint8)


def bering_shores(view, shelf, land):
    """Track the exposed crossing, retaining the facing mainland shores."""
    # As the shelf disappears, include a little adjacent land so both sides
    # remain legible. Taper the inland margin away from the strait. Only
    # the dated land grid determines the seaward edge and when it splits.
    cx, cy = bering_point(view, -169, 65.6)
    y, x = np.ogrid[:land.shape[0], :land.shape[1]]
    taper = np.maximum(0, 1 - ((x-cx)/245)**2 - ((y-cy)/138)**2)
    flooded = 1 - (land & shelf).sum() / shelf.sum()
    distance = cv2.distanceTransform(1 - shelf, cv2.DIST_L2, 5)
    region = land & (distance <= 57 * flooded * taper)

    # Use mainland connectivity on the unmodified map. Discard offshore
    # islands and hairline spurs before tracing each mainland's main patch.
    _, mainland = cv2.connectedComponents(land)
    shores = {mainland[y, x] for x, y in (bering_point(view, 175, 65), bering_point(view, -160, 65))}
    if 0 in shores:
        raise ValueError("Check Bering mainland anchors")
    region = cv2.morphologyEx(region, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    result = np.zeros_like(land)
    for coast in shores:
        count, labels, stats, _ = cv2.connectedComponentsWithStats(region & (mainland == coast))
        if count < 2:
            raise ValueError("Missing Bering shore")
        result[labels == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])] = 1
    return result


def save(path, mask, tolerance=1.6):
    field = distance_mask(mask, tolerance)
    if field[[0, -1]].any() or field[:, [0, -1]].any():
        raise ValueError("Insufficient room for the halo")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), field, [cv2.IMWRITE_PNG_COMPRESSION, 9]):
        raise OSError(path)
    print(f"Saved {path} ({path.stat().st_size} bytes)")


def build_messinian(view):
    x, y = view["origin"]
    ages = {frame_key(age): age for age in FRAMES}
    for spec in view["masks"]:
        # The first listed frame supplies the shared outline.
        reference = None
        for frame in spec["frames"]:
            basin = mediterranean(ages[frame])
            crop = basin[y:y+WIDTH//2, x:x+WIDTH].copy()
            if basin.shape[1] != view["gridWidth"] or crop.sum() != basin.sum():
                raise ValueError("Check event mask registration")
            if reference is None:
                reference = crop
            if np.count_nonzero(crop != reference) > .01 * reference.sum():
                raise ValueError(f"Frame {frame} needs its own regional mask")
        save(FOLDER / spec["file"], reference)


def build_bering(view):
    shelf = bering_shelf(view, "21000bp")
    for spec in view["masks"]:
        frame, = spec["frames"]
        path = BERING / spec["file"]
        if frame in (frame_key(.021), "21000bp"):
            save(path, shelf if frame == "21000bp" else bering_shelf(view, frame))
        else:
            land = bering_land(view, f"recent/surfaces/8192/{frame}")
            save(path, bering_shores(view, shelf, land), tolerance=.75)


def build_siberia(view):
    """Pad the reviewed, plate-specific fields to one common catalogue crop."""
    origin = np.array(view["origin"])
    folder = ROOT / "textures/events/siberian-traps"
    fields = {}
    for age in (252, 251, 250):
        study = ROOT / f"texture_generator/output/siberia/{age}Ma"
        record = json.loads((study / "study.json").read_text())
        grid = record["view"]
        frame = frame_key(age)
        name = f"basalt_{frame}.png"
        if (record["ma"] != age or record["index"] != FRAMES[age]["index"] or grid["gridWidth"] != view["gridWidth"]
                or {"file":name, "frames":[frame]} not in view["masks"]):
            raise ValueError(f"Check Siberian outline registration at {age} Ma")
        x, y = np.array(grid["origin"]) - origin
        pixels = cv2.imread(str(study / "outline.png"), cv2.IMREAD_UNCHANGED)
        if (pixels is None or pixels.dtype != np.uint8 or pixels.ndim != 2 or pixels.max() < 128
                or pixels[[0, -1]].any() or pixels[:, [0, -1]].any() or min(x, y) < 0):
            raise ValueError(f"Invalid Siberian rock outline at {age} Ma")
        field = np.zeros((416, 832), np.uint8)
        field[y:y+pixels.shape[0], x:x+pixels.shape[1]] = pixels
        fields[name] = field
    folder.mkdir(parents=True, exist_ok=True)
    for name, field in fields.items():
        if not cv2.imwrite(str(folder / name), field, [cv2.IMWRITE_PNG_COMPRESSION, 9]):
            raise OSError(folder / name)


if __name__ == "__main__":
    import kpg
    builders = {"messinian": build_messinian, "bering": build_bering, "siberian-traps": build_siberia}
    for site in kpg.CROPS:
        builders[site] = lambda view, site=site: kpg.build_masks(site, view)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", choices=builders, help="Build just this event")
    args = parser.parse_args()
    catalogue = json.loads((ROOT / "data/regional-events.json").read_text(encoding="utf-8"))
    for name, build in builders.items():
        if args.event is None or args.event == name:
            build(next(evt for evt in catalogue if evt["id"] == name)["views"][0])
