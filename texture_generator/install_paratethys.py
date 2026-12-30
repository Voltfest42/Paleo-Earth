"""Install the checked 10 and 15 Ma bakes and update the Caspian shoreline locally."""
import sys

import cv2
import numpy as np

import check_timeline
import climate_maps
from frames import frame_id
import paratethys
from timeline import OUTPUT
import topography
from reference_data import HERE

ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
from generate_continent_outlines import generate_outlines
from texture_layout import DEEP_SURFACE, continent_files, install, surface_files


def install_age(age):
    if age not in paratethys.AGES:
        raise ValueError("No Caspian correction at this age")
    index = frame_id(age)
    check_timeline.check(age)
    # Keep the existing hand-edited IDs everywhere outside the inferred shore.
    # Work in the same 8K registration as the land mask, then downsample once.
    land = cv2.imread(str(OUTPUT / f"{age}Ma/masks/land.png"), cv2.IMREAD_GRAYSCALE)
    coverage = cv2.resize(land, (2048, 1024), interpolation=cv2.INTER_AREA)
    footprint = paratethys.correct_reference(np.full_like(land, 255), age)
    water = cv2.resize(footprint, (2048, 1024), interpolation=cv2.INTER_AREA) < 128
    if np.any(coverage[water] >= 128):
        raise ValueError("Caspian outline disagrees with the staged land mask")
    ids, outline = [ROOT / path for path, _ in continent_files(index)]
    pixels = cv2.imread(str(ids), cv2.IMREAD_UNCHANGED)
    if pixels is None or pixels.shape != (1024, 2048, 4):
        raise ValueError(f"Bad continent IDs at {ids}")
    pixels[water, :3] = 0
    folder = OUTPUT / f"{age}Ma"
    if not cv2.imwrite(str(folder / ids.name), pixels) or not generate_outlines(
            folder / ids.name, folder / outline.name, thickness=3):
        raise OSError("Could not stage Caspian layers")
    topography.bake(age)
    climate_maps.bake(age)
    for path, _ in surface_files(DEEP_SURFACE, index):
        install(OUTPUT / "textures" / path.removeprefix(DEEP_SURFACE + "/"), ROOT / path)
    for path in (ids, outline):
        install(folder / path.name, path)
    print(f"Installed {age} Ma with {water.sum()} Caspian water cells on the picking map")


if __name__ == "__main__":
    for age in paratethys.AGES:
        install_age(age)
