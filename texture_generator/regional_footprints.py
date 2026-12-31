"""Build cropped distance masks for the regional event overlay."""
import json
from pathlib import Path

import cv2
import numpy as np

import earth
import messinian
import topography
from frames import FRAMES

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "textures/events/messinian"
WIDTH = 1152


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


def distance_mask(mask):
    """Encode signed distance at two grey levels per texel, positive inside."""
    # Keep the simplified outline and island holes of the original vector layer.
    paths, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    rings = [cv2.approxPolyDP(path, 1.6, True) for path in paths if cv2.contourArea(path) >= 48]
    inside = cv2.fillPoly(np.zeros_like(mask), rings, 1)
    if not rings or np.count_nonzero(mask != inside) > .025 * mask.sum():
        raise ValueError("Too much detail lost during simplification")
    distance = (cv2.distanceTransform(inside, cv2.DIST_L2, 5)
                - cv2.distanceTransform(1 - inside, cv2.DIST_L2, 5))
    distance -= .5 * np.sign(distance)
    smooth = cv2.GaussianBlur(distance, (5, 5), .7)
    return np.clip(np.rint(127.5 + 2 * smooth), 0, 255).astype(np.uint8)


def build():
    events = json.loads((ROOT / "data/regional-events.json").read_text(encoding="utf-8"))
    view = next(event for event in events if event["id"] == "messinian")["views"][0]
    x, y = view["origin"]
    ages = {row["index"]: age for age, row in FRAMES.items()}
    FOLDER.mkdir(parents=True, exist_ok=True)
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
        field = distance_mask(reference)
        if field[[0, -1]].any() or field[:, [0, -1]].any():
            raise ValueError("Insufficient room for the halo")
        path = FOLDER / spec["file"]
        if not cv2.imwrite(str(path), field, [cv2.IMWRITE_PNG_COMPRESSION, 9]):
            raise OSError(path)
        print(f"Saved {path} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
