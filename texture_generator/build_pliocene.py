"""Offline PALEO-PGEM climate and surface snapshots on the reviewed 5 Ma terrain."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
import json
import sys

import cv2
import numpy as np
from netCDF4 import Dataset
from PIL import Image

import climate_maps
import earth
import generate
import paleoland
import topography
from frames import frame_id
from reference_data import HERE, SOURCES, digest

ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))
from texture_layout import RECENT, install, pliocene_files

# Barreto et al. (2023), doi:10.1111/geb.13683. Annual ensemble means.
# Figshare files 42383337 and 42383343, also available on Zenodo (21327244).
INPUTS = {
    "bio1": "dd9b50dcb3390644e20d816f17ad2071144886143d1da0308122fc452aa4f919",
    "bio12": "fb5a6d7b271100eb1da2a39eed20fcdf39b700988b23ba97dc63a435c5e78e0d",
}
TERRAIN = 5
OUTPUT = HERE / "output/pliocene"


def validate_grid(ds, name):
    if (ds[name].dimensions != ("time", "latitude", "longitude")
            or not np.array_equal(ds["longitude"][:], np.arange(-179.5, 180))
            or not np.array_equal(ds["latitude"][:], np.arange(83.5, -65, -1))
            or ds["time"].units != "years since 1970"
            or not np.array_equal(ds["time"][:], -20 - 1000 * np.arange(5001))):
        raise ValueError(f"Unexpected PALEO-PGEM grid or age convention: {name}")


def snapshot(name, year):
    # The first sample is 1950. Average the eleven millennial samples
    # centred on the slider date, preserving missing ocean and polar cells.
    k = year // 1000
    with Dataset(SOURCES / f"pliocene/{name}.nc") as ds:
        validate_grid(ds, name)
        values = ds[name][k-5:k+6].mean(axis=0).filled(np.nan).astype(np.float32)
    limits = (-80, 60) if name == "bio1" else (0, 20000)
    if not (np.isfinite(values).sum() > 15000 and limits[0] <= np.nanmin(values)
            and np.nanmax(values) <= limits[1]):
        raise ValueError(f"Unexpected {name} field at {year} BP")
    out = np.full((180, 360), np.nan, np.float32)
    out[6:155] = values if name == "bio1" else values / 365.25
    return out


def blend_land(values, base, fraction):
    # Interpolate valid land separately, so a missing ocean cell does not
    # chill or dry the adjacent coast. Fade to the base across coverage gaps.
    valid = np.isfinite(values)
    support = earth.blur(valid.astype(np.float32), .6)
    mean = earth.blur(np.where(valid, values, 0), .6) / np.maximum(support, 1e-6)
    weight = earth.smooth(.05, .6, support) * np.float32(fraction)
    return base + weight * (mean - base)


def climate(year):
    if type(year) is not int or year % 10000 or not 2580000 < year < 5000000:
        raise ValueError("Choose a 10 ka step between 2.58 and 5 Ma")
    # Keep the 5 Ma climate as the ocean and polar background. Ease the
    # change of data source over the last part of the interval.
    weight = 1 - earth.smooth(3500000, 5000000, year)
    fields = {}
    anchors = climate_maps.fields(TERRAIN)
    for mode, name in (("temperature", "bio1"), ("rainfall", "bio12")):
        field, nodes = anchors[mode]
        base = earth.sample(field, 360, 0, 180, nodes=nodes)
        fields[mode] = blend_land(snapshot(name, year), base, weight)
    return fields, anchors


@lru_cache(maxsize=1)
def inputs():
    hashes = paleoland.provenance(TERRAIN)
    for name, expected in INPUTS.items():
        path = SOURCES / f"pliocene/{name}.nc"
        if digest(path) != expected:
            raise ValueError(f"Unexpected source: {path}")
        hashes[path.relative_to(ROOT).as_posix()] = expected
    return hashes


def bake(year, *, draft=False):
    cv2.setNumThreads(2)
    width = 1024 if draft else generate.MASTER_WIDTH
    key = f"{year}bp"
    directory = OUTPUT / str(width) / key
    directory.mkdir(exist_ok=True, parents=True)
    metadata = directory / "bake.json"
    hashes = inputs()
    fields, anchors = climate(year)
    settings = generate.read_settings()
    # Match the 5 Ma surface exactly. The thematic pipeline separately
    # repairs two rows at the poles before it derives its coastline.
    dem = earth.load_dem(generate.MASTER_WIDTH, paleoland.paths(TERRAIN)[0])
    if draft:
        dem = earth.resize(dem, width, cv2.INTER_AREA)
    land = (dem > 0).astype(np.uint8) * 255

    def prepare(size, options):
        # Hold relief, ice-sheet outlines and procedural detail still, so
        # differences in the trial frames come from the climate fields.
        result = paleoland.prepare_fields(TERRAIN, size, options, dem, anchors["temperature"][0],
                                          anchors["rainfall"][0], paleoland.ice_margin(TERRAIN))
        # Terrestrial climate must not open holes in the Arctic sea ice.
        def land_shader(data, settings, band, mask, above, t, rain, *detail):
            t = earth.sample(fields["temperature"], size, band.start, band.stop)
            rain = earth.sample(fields["rainfall"], size, band.start, band.stop)
            return paleoland.ancient_land(data, settings, band, mask, above, t, rain, *detail)
        result["land_shader"] = land_shader
        return result

    metadata.unlink(missing_ok=True)
    generate.bake(directory, width, settings, generate.read_overrides(HERE / "overrides/5Ma", width),
                  frame=frame_id(TERRAIN), provider=prepare)
    mask = cv2.imread(str(directory / "masks/land.png"), cv2.IMREAD_UNCHANGED)
    if not np.array_equal(mask, land):
        raise ValueError("Surface and 5 Ma land mask disagree")
    generate.export(directory, settings, key, texture_root=directory / RECENT, master_width=width)
    if not draft:
        topography.repair(dem, TERRAIN)
        thematic = (dem > 0).astype(np.uint8) * 255
        if not np.array_equal(land[1:-1], thematic[1:-1]):
            raise ValueError("Unexpected change to the 5 Ma coast")
        land = thematic
    for tier, (size, _, _) in generate.TIERS.items():
        if size > width:
            continue
        coverage, edge = climate_maps.coastline(land, size)
        for mode, field in fields.items():
            ocean, nodes = anchors[mode]
            rgb = climate_maps.render(field, False, climate_maps.PALETTES[mode]["stops"], coverage, edge,
                                      ocean_field=earth.sample(ocean, 720, 0, 360, nodes=nodes))
            topography.save_diffuse(directory / f"textures/{mode}/recent", tier, TERRAIN, rgb,
                                    settings["jpeg_quality"], index=key)
    output = {path: digest(directory / path) for path, _ in pliocene_files(year) if not draft or "/low/" in path}
    metadata.write_text(json.dumps(dict(year=year, width=width, terrainMa=TERRAIN, settings=settings,
                                        input_sha256=hashes, output_sha256=output), indent=2) + "\n")
    return year


def install_bakes(years):
    checked = []
    for year in years:
        directory = OUTPUT / str(generate.MASTER_WIDTH) / f"{year}bp"
        meta = json.loads((directory / "bake.json").read_text())
        if (meta["year"] != year or meta["width"] != generate.MASTER_WIDTH
                or meta["terrainMa"] != TERRAIN or meta["input_sha256"] != inputs()):
            raise ValueError(f"Stale or mismatched Pliocene bake: {year}")
        for path, (fmt, mode, size) in pliocene_files(year):
            file = directory / path
            if digest(file) != meta["output_sha256"][path]:
                raise ValueError(f"Changed file: {file}")
            with Image.open(file) as im:
                if (im.format, im.mode, im.size) != (fmt, mode, (size, size//2)):
                    raise ValueError(f"Bad texture: {file}")
                im.load()
            checked.append((file, ROOT / path))
    print(f"Verified {len(checked)} files, installed {sum(install(*pair) for pair in checked)} locally")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--draft", action="store_true", help="Render 1K previews")
    action.add_argument("--install", action="store_true", help="Install the scheduled 8K bakes locally")
    parser.add_argument("--years", type=int, nargs="+", help="Years BP, in 10,000-year steps")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if args.install and args.years:
        parser.error("--install uses the scheduled dates")
    if args.years:
        years = sorted(set(args.years))
    else:
        from recent_schedule import pliocene_years
        years = pliocene_years()
    if args.install:
        install_bakes(years)
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            for year in pool.map(partial(bake, draft=args.draft), years):
                print(f"Verified {year} BP", flush=True)
