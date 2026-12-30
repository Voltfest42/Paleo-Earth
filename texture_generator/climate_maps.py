"""Bake diffuse-only temperature and precipitation maps with PaleoDEM shorelines."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json

import cv2
import numpy as np

from earth import DAYS, climate, resize, sample, temperature
from generate import TIERS, read_settings
from paleoland import RAIN, RAIN_SHA256, precipitation, temperature_ages
from reference_data import HERE, TEMP, digest
from topography import elevation, save_diffuse
from frames import BASE_AGES as AGES, FRAMES, parse_age

PALETTES = json.loads((HERE.parent / "data/climate-maps.json").read_text(encoding="utf-8"))
DEST = HERE.parent / "textures"


def fields(age):
    if FRAMES[age]["source"] == "lgm":
        import lgm
        return lgm.fields()
    # Share the surface pipeline's temperature anchors, including the 65 Ma correction.
    arrays = [temperature(TEMP.parent / f"{a:03}_temp.csv") for a in temperature_ages(age)]
    temp = np.mean(arrays, axis=0)
    # Scotese et al., The Cretaceous World, figure 3B gives mm/day.
    # Modern GPCP has cell centres, while the two PALEOMAP fields use grid nodes.
    rain = precipitation(age) if age else climate()[1] / DAYS.sum()
    if not np.isfinite(temp).all() or not np.isfinite(rain).all() or rain.min() < 0:
        raise ValueError(f"Invalid climate data at {age} Ma")
    return {"temperature": (temp, True), "rainfall": (rain, age != 0)}


def coastline(land, width):
    """Subpixel land coverage and a narrow, longitude-wrapped shoreline at each tier."""
    coverage = resize(land, width, cv2.INTER_AREA)
    wrapped = cv2.copyMakeBorder(coverage, 0, 0, 1, 1, cv2.BORDER_WRAP)
    edge = cv2.morphologyEx(wrapped, cv2.MORPH_GRADIENT, cv2.getStructuringElement(
        cv2.MORPH_CROSS, (3, 3)), borderType=cv2.BORDER_REPLICATE)[:, 1:-1]
    return coverage, edge


def render(field, nodes, stops, coverage, edge, *, ocean_field=None):
    """Interpolate climate in physical units. Only the coast uses elevation."""
    levels = [row[0] for row in stops]
    values = np.linspace(levels[0], levels[-1], 4097)
    def palette(which):
        rgb = np.array([list(bytes.fromhex(row[which][1:])) for row in stops])
        return np.stack([np.interp(values, levels, channel) for channel in rgb.T], axis=1).astype(np.float32)
    land, sea = palette(1), palette(2)
    scale = (len(values)-1)/(levels[-1]-levels[0])
    height, width = coverage.shape
    out = np.empty((height, width, 3), np.uint8)
    for y in range(0, height, 128):
        band = slice(y, min(height, y+128))
        data = sample(field, width, band.start, band.stop, nodes=nodes)
        idx = np.clip(np.rint((data-levels[0])*scale), 0, len(values)-1).astype(np.int32)
        if ocean_field is None:
            ocean = sea[idx]
        else:
            marine = sample(ocean_field, width, band.start, band.stop, nodes=nodes)
            ocean = sea[np.clip(np.rint((marine-levels[0])*scale), 0, len(values)-1).astype(np.int32)]
        rgb = ocean + (land[idx]-ocean) * (coverage[band, :, None] / np.float32(255))
        ink = edge[band, :, None] * np.float32(.59/255)
        out[band] = np.rint(rgb + (np.array([12, 26, 42], np.float32)-rgb)*ink).astype(np.uint8)
    return out


def bake(age):
    cv2.setNumThreads(1)
    quality = read_settings()["jpeg_quality"]
    land = (elevation(age) > 0).astype(np.uint8) * 255
    inputs = fields(age)
    for tier, (width, _, _) in TIERS.items():
        coverage, edge = coastline(land, width)
        for mode, (field, nodes) in inputs.items():
            image = render(field, nodes, PALETTES[mode]["stops"], coverage, edge)
            save_diffuse(DEST / mode / "deep_time", tier, age, image, quality)
    return age


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ages", type=parse_age, nargs="+", choices=AGES, default=AGES)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    ages = list(dict.fromkeys(args.ages))
    if digest(RAIN) != RAIN_SHA256:
        raise ValueError(f"Unexpected precipitation archive at {RAIN}")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for i, age in enumerate(pool.map(bake, ages), 1):
            print(f"{i}/{len(ages)}  {age} Ma", flush=True)
