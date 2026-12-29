"""Bake and install one glacial frame locally. Never deploy or modify legacy frames."""
import argparse
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

import check_timeline
import climate_maps
from frames import FRAMES, frame_id, parse_age
from reference_data import HERE
import timeline
import topography

sys.path.insert(0, str(HERE.parent / "scripts"))
from generate_continent_outlines import generate_outlines
from texture_layout import BORDERS, DEEP_SURFACE, TIERS, continent_files

SITE = HERE.parent


def extend_ids(reference, land):
    """Continue existing picking IDs across exposed shelves, including the seam."""
    # White is deliberately unassigned in the project's present-day islands.
    width = reference.shape[1]
    mask = cv2.resize(land, (width, width//2), interpolation=cv2.INTER_AREA) >= 128
    pad = width // 8
    seeds = cv2.copyMakeBorder(reference, 0, 0, pad, pad, cv2.BORDER_WRAP)
    known = seeds.any(axis=2)
    _, labels = cv2.distanceTransformWithLabels((~known).astype(np.uint8),
                        cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    lookup = np.zeros((labels.max()+1, 3), np.uint8)
    lookup[labels[known]] = seeds[known]
    colors = lookup[labels[:, pad:pad+width]]
    colors[~mask] = 0
    return cv2.cvtColor(colors, cv2.COLOR_BGR2BGRA)


def geography(age, land):
    frame = frame_id(age)
    reference = FRAMES[age]["borderSource"]
    reference_path, _ = next(continent_files(reference))
    im = cv2.imread(str(SITE / reference_path))
    if im is None or im.shape[:2] != (1024, 2048):
        raise ValueError("Missing or invalid continent reference")
    dest, outline = (SITE / name for name, _ in continent_files(frame))
    if not cv2.imwrite(str(dest), extend_ids(im, land)) or not generate_outlines(dest, outline, 2):
        raise OSError("Cannot write continent overlays")
    # Political lines trace modern countries, including their modern coasts.
    for tier, (k, _) in TIERS.items():
        folder = SITE / BORDERS / tier
        shutil.copyfile(folder / f"earth_borders_{k}k_{reference}.png",
                        folder / f"earth_borders_{k}k_{frame}.png")


def build(age, reuse=False):
    if FRAMES[age]["source"] != "lgm":
        raise ValueError("This builder is for the glacial event provider only")
    if not reuse:
        timeline.bake(age)
    print(check_timeline.check(age), flush=True)
    directory = timeline.OUTPUT / f"{age}Ma"
    land = cv2.imread(str(directory / "masks/land.png"), cv2.IMREAD_GRAYSCALE)
    topography.bake(age)
    climate_maps.bake(age)
    geography(age, land)
    for tier, (size, rough) in TIERS.items():
        for channel in ("diffuse", "normal", "roughness"):
            k = rough if channel == "roughness" else size
            rel = Path(tier) / f"earth_{channel}_{k}k_{frame_id(age)}.jpg"
            shutil.copyfile(timeline.OUTPUT / "textures" / rel, SITE / DEEP_SURFACE / rel)
    print(f"Installed all map types, tiers and overlays for {age} Ma")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--age", type=parse_age, choices=tuple(FRAMES), default=.021)
    parser.add_argument("--reuse", action="store_true", help="Use verified timeline surface output")
    args = parser.parse_args()
    build(args.age, args.reuse)
