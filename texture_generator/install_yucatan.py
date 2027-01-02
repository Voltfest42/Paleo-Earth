"""Install the four checked background maps with revised Yucatán shorelines locally."""
import cv2
import numpy as np

import build_event
import check_timeline
import climate_maps
from frames import frame_key
from reference_data import HERE
from timeline import OUTPUT
import topography
import yucatan
from texture_layout import continent_files, install, staged_surfaces


def update_ids(pixels, land, age):
    """Match the new coast without relabelling hand-assigned continents elsewhere."""
    # Include the 2K pixels touching the shore so small registration differences in
    # the original picking map cannot leave a line of pickable cells offshore.
    changed = yucatan.correct_reference(np.full_like(land, 255), age)
    area = cv2.resize(changed, (2048, 1024), interpolation=cv2.INTER_AREA) < 255
    area = cv2.dilate(area.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    dry = cv2.resize(land, (2048, 1024), interpolation=cv2.INTER_AREA) >= 128
    seeds = pixels[..., :3].copy()
    seeds[~dry] = 0
    labels = build_event.extend_ids(seeds, land)
    pixels[area] = labels[area]
    if not area.any() or not np.array_equal(pixels[area, :3].any(axis=1), dry[area]):
        raise ValueError(f"Incorrect continent coverage at {age} Ma")


def install_age(age):
    if age not in yucatan.REGULAR:
        raise ValueError("Expected a regular Yucatán frame")
    check_timeline.check(age)
    folder = OUTPUT / f"{age}Ma"
    land = cv2.imread(str(folder / "masks/land.png"), cv2.IMREAD_GRAYSCALE)
    ids, outline = [HERE.parent / path for path, _ in continent_files(frame_key(age))]
    pixels = cv2.imread(str(ids), cv2.IMREAD_UNCHANGED)
    if pixels is None or pixels.shape != (1024, 2048, 4):
        raise ValueError(f"Bad continent IDs at {ids}")
    update_ids(pixels, land, age)
    if not cv2.imwrite(str(folder / ids.name), pixels) or not build_event.generate_outlines(
            folder / ids.name, folder / outline.name, thickness=3):
        raise OSError("Could not stage Yucatán layers")
    topography.bake(age)
    climate_maps.bake(age)
    for source, path, _ in staged_surfaces(age):
        install(OUTPUT / source, HERE.parent / path)
    for path in (ids, outline):
        install(folder / path.name, path)
    print(f"Installed {age} Ma with revised Yucatán shelf", flush=True)


if __name__ == "__main__":
    cv2.setNumThreads(2)
    for age in yucatan.REGULAR:
        install_age(age)
