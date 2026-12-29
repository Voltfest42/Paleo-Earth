"""Bake the recent thematic maps from the same dated grids as the surfaces."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from time import perf_counter

import cv2
import numpy as np

from build_recent_surfaces import OUT, key, read_mask
import climate_maps
from earth import resize
from generate import MASTER_WIDTH, TIERS, read_settings
from recent import Reconstruction, SEA_EXTENSION, SEA_STACK, VOLUMES, sea_level
from recent_schedule import map_years
from reference_data import HERE, digest
import topography

DEST = HERE.parent / "textures"
REPORT = HERE / "output/recent/maps"


def check_inputs(report, hashes):
    # Earlier surface runs predate the two extensions to the time series.
    first_use = {SEA_EXTENSION.name: 26000, SEA_STACK.name: 100000, VOLUMES.name: 100000}
    for name, value in hashes.items():
        if name not in report["sha256"] and report["years_bp"] <= first_use.get(name, -1):
            continue
        if report["sha256"].get(name) != value:
            raise ValueError(f"{name} missing or changed since the {report['years_bp']} BP surface bake")


def source(age):
    directory = OUT / str(MASTER_WIDTH) / key(age)
    report = json.loads((directory / "bake.json").read_bytes())
    if (report["years_bp"] != age or report["width"] != MASTER_WIDTH
            or report["global_curve_m"] != round(sea_level(age), 3)):
        raise ValueError(f"Wrong surface reference at {age} BP")
    return directory, report


def save_report(group, age, directory, **details):
    dest = REPORT / group
    dest.mkdir(parents=True, exist_ok=True)
    data = dict(years_bp=age, sea_level_m=round(sea_level(age), 3),
                surface_report=digest(directory / "bake.json"),
                coastline=digest(directory / "masks/land.png"), **details)
    path = dest / (key(age) + ".json")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    tmp.replace(path)


def save(mode, tier, age, rgb, quality):
    topography.save_diffuse(DEST / mode / "recent", tier, age, rgb, quality, index=key(age))


def terrain_map(run, age, quality):
    directory, report = source(age)
    check_inputs(report, run.hashes)
    z, ice, height = run.geography(age)
    del ice, height
    land = read_mask(directory, "land", MASTER_WIDTH)
    if not np.isfinite(z).all() or not np.array_equal(z > 0, land > 0):
        raise ValueError(f"Topography does not match the approved coastline at {age} BP")
    # Tint before downsampling so coastline coverage survives all three tiers.
    high = topography.tint(z, TIERS["high"][0])
    for tier, (width, _, _) in TIERS.items():
        rgb = high if high.shape[1] == width else resize(high, width, cv2.INTER_AREA)
        save("topography", tier, age, rgb, quality)
    save_report("topography", age, directory, metres=[float(z.min()), float(z.max())],
                palette=digest(topography.PALETTE), quality=quality)


def climate_map(run, age, quality):
    directory, report = source(age)
    check_inputs(report, run.shared_hashes)
    land = read_mask(directory, "land", MASTER_WIDTH)
    ice = read_mask(directory, "ice", MASTER_WIDTH)
    fields, provenance = run.fields(age, ice)
    for tier, (width, _, _) in TIERS.items():
        coverage, edge = climate_maps.coastline(land, width)
        for mode, (field, ocean) in fields.items():
            rgb = climate_maps.render(field, False, climate_maps.PALETTES[mode]["stops"],
                                      coverage, edge, ocean_field=ocean)
            save(mode, tier, age, rgb, quality)
    save_report("climate", age, directory, **provenance, quality=quality,
                palette=digest(HERE.parent / "data/climate-maps.json"))


def batch(job):
    group, ages = job
    cv2.setNumThreads(1)
    quality = read_settings()["jpeg_quality"]
    if group == "topography":
        run, bake = Reconstruction(MASTER_WIDTH), terrain_map
    else:
        from recent_climate import MapClimate
        run, bake = MapClimate(), climate_map
    for age in ages:
        start = perf_counter()
        bake(run, age, quality)
        print(f"Verified {group} {age} BP in {perf_counter()-start:.1f}s", flush=True)


def build(group, ages, jobs):
    schedule = map_years()
    if ages and set(ages) - set(schedule["topography" if group != "climate" else "temperature"]):
        raise ValueError("Choose scheduled map dates in years BP")
    for mode in ("topography", "climate") if group == "all" else (group,):
        dates = schedule["topography" if mode == "topography" else "temperature"]
        selected = dates if ages is None else [a for a in dict.fromkeys(ages) if a in dates]
        if not selected:
            continue
        count = min(jobs, len(selected))
        tasks = [(mode, selected[i::count]) for i in range(count)]
        if count == 1:
            batch(tasks[0])
        else:
            with ProcessPoolExecutor(max_workers=count) as pool:
                list(pool.map(batch, tasks))
        print(f"Finished {len(selected)} {mode} dates", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=("all", "topography", "climate"), default="all")
    parser.add_argument("--ages", type=int, nargs="+", help="Selected integer years BP")
    parser.add_argument("--jobs", type=int, choices=range(1,5), default=2)
    args = parser.parse_args()
    build(args.group, args.ages, args.jobs)
