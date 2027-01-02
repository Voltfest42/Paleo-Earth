"""Bake a separate elevation and bathymetry base map from the signed PaleoDEMs."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json

import cv2
import numpy as np
import paratethys
import yucatan
from PIL import Image

from frames import BASE_AGES as AGES, FRAMES, frame_id, frame_key, parse_age
from earth import load_dem, resize
from generate import MASTER_WIDTH, TIERS, ocean_selection, read_settings
from reference_data import HERE, WORK

DEST = HERE.parent / "textures/topography/deep_time"
PALETTE = HERE.parent / "data/topography.json"

# Negative land elevations need a separate ramp from water depth.
DEPRESSION = json.loads(PALETTE.read_text(encoding="utf-8"))["depression"]


def colors():
    """Signed metre lookup. Zero is water, any positive elevation is land."""
    data = json.loads(PALETTE.read_text(encoding="utf-8"))
    def ramp(stops):
        levels, rgb = zip(*stops)
        values = np.array([list(bytes.fromhex(c[1:])) for c in rgb])
        samples = np.arange(levels[-1] + 1)
        return np.stack([np.interp(samples, levels, c) for c in values.T], axis=1)
    sea = ramp(data["ocean"])
    land = ramp(data["land"])
    return np.rint(np.vstack((sea[::-1], land[1:]))).astype(np.uint8), len(sea) - 1


def repair(z, age):
    """Use the approved edits on a working height field before tinting or tracing a coastline."""
    # A few files have scale extrema in the first polar samples.
    z[0] = np.median(z[1])
    z[-1] = np.median(z[-2])
    # Isolated spikes along the wrap show up as a dashed line. Interpolate
    # only outlying seam samples bracketed by deep water on both sides.
    left, right = z[:, -4], z[:, 4]
    ocean = (left < -1200) & (right < -1200)
    for j in range(-2, 3):
        target = z[:, j]
        bad = ocean & ((target > np.maximum(left, right) + 1200) |
                       (target < np.minimum(left, right) - 1200))
        target[bad] = (left[bad] * (4-j) + right[bad] * (4+j)) / 8
    path = HERE / f"overrides/{age}Ma/deep_ocean.png"
    if path.exists():
        brush = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if brush is None or brush.shape[:2] != z.shape:
            raise ValueError(f"Expected an 8K ocean mask at {path}")
        if brush.ndim == 3:
            brush = brush[..., [2, 3]] if brush.shape[2] == 4 else brush[..., 2]
        y, x = np.where(ocean_selection(brush))
        # Blend into neighboring bathymetry instead of painting a flat trench.
        donors = np.stack([z[y, (x + offset) % z.shape[1]] for offset in (-16, -8, 8, 16)])
        valid = donors < -1000
        count = valid.sum(axis=0)
        mean = np.where(valid, donors, 0).sum(axis=0) / np.maximum(count, 1)
        z[y, x] = np.where(count, mean, -4000)
    if age in (10, 15, 20, 25, 30):
        # Sparse 8K clone coordinates and opacity from the New Zealand repairs.
        with np.load(HERE / f"topography_edits/{age}Ma.npz") as brush:
            y, x = brush["y"], brush["x"]
            sample = z[brush["source_y"], brush["source_x"]]
            z[y, x] += (sample - z[y, x]) * (brush["opacity"].astype(np.float32) / 255)


def tint(z, width, *, water_level=None):
    lut, zero = colors()
    if water_level is not None:
        if water_level.shape != z.shape:
            raise ValueError("Bed and water level grids must match")
        levels, colors_hex = zip(*DEPRESSION)
        stops = np.array([list(bytes.fromhex(c[1:])) for c in colors_hex])
    rgb = np.empty((width // 2, width, 3), np.uint8)
    factor = z.shape[1] // width
    for start in range(0, len(rgb), 128):
        rows = slice(start*factor, (start+128)*factor)
        bed = z[rows]
        level = 0 if water_level is None else water_level[rows]
        # Water depth is local. Dry elevations keep the global reference.
        idx = np.clip(np.ceil(bed - level), -zero, len(lut)-zero-1).astype(np.int32) + zero
        pixels = lut[idx]
        if water_level is not None:
            dry = (bed <= 0) & (bed > level)
            if dry.any():
                values = bed[dry]
                pixels[dry] = np.rint(np.stack([np.interp(values, levels, c) for c in stops.T], axis=1))
        rgb[start:start+128] = cv2.resize(pixels, (width, len(bed)//factor), interpolation=cv2.INTER_AREA)
    return rgb


def elevation(age, *, include_ice=False):
    """Canonical 8K elevation grid for the relief and climate maps."""
    ice = None
    if FRAMES[age]["source"] == "lgm":
        import lgm
        z, ice = lgm.terrain(MASTER_WIDTH)
    elif age in yucatan.REGULAR:
        z = yucatan.regular_dem(age, MASTER_WIDTH)
    else:
        z = load_dem(MASTER_WIDTH, WORK / f"paleodems/{frame_id(age)}_paleodem_{age}.nc")
    if not np.isfinite(z).all():
        raise ValueError(f"Invalid elevation at {age} Ma")
    repair(z, age)
    paratethys.restore(z, age)
    return (z, ice) if include_ice else z


def save_diffuse(root, tier, age, pixels, quality, *, index=None):
    folder = root / tier
    folder.mkdir(parents=True, exist_ok=True)
    suffix = frame_key(age) if index is None else index
    path = folder / f"earth_diffuse_{TIERS[tier][0]//1024}k_{suffix}.jpg"
    tmp = path.with_suffix(".tmp.jpg")
    Image.fromarray(pixels).save(tmp, quality=quality, subsampling=0, optimize=True)
    tmp.replace(path)


def bake(age):
    cv2.setNumThreads(1)
    settings = read_settings()
    diffuse = tint(elevation(age), TIERS["high"][0])
    for tier, (width, _, _) in TIERS.items():
        pixels = resize(diffuse, width, cv2.INTER_AREA) if width < diffuse.shape[1] else diffuse
        save_diffuse(DEST, tier, age, pixels, settings["jpeg_quality"])
    return age


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ages", type=parse_age, nargs="+", choices=AGES, default=AGES)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    ages = list(dict.fromkeys(args.ages))
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for i, age in enumerate(pool.map(bake, ages), 1):
            print(f"{i}/{len(ages)}  {age} Ma", flush=True)
