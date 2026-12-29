"""Bake dated surface proofs into a private directory. No installation or network."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from time import perf_counter

import cv2
import numpy as np

import build_recent
import generate
import recent
from recent_schedule import recent_years
from recent_surface import Surfaces
from reference_data import HERE, digest, verify

AGES = (0, 1000, 3000, 6000, 9000, 11000, 12000, 13500, 15000, 18000, 21000, 24000, 26000,
        27000, 32000, 46000, 64000, 80000, 100000, 120000, 140000, 400000, 630000,
        1000000, 1460000, 2580000)
OUT = HERE / "output/recent/surfaces"
EDITS = HERE / "overrides/recent"
EXTRA = ("satellite", "ice_cover")


def key(age):
    if type(age) is not int or not 0 <= age <= recent.MAX_YEAR:
        raise ValueError(f"Choose integer years from 0 to {recent.MAX_YEAR} BP")
    return f"{age:05d}bp"


def tiers(width):
    return [tier for tier, sizes in generate.TIERS.items() if max(sizes) <= width]


def read_mask(folder, name, width):
    path = folder / "masks" / (name + ".png")
    pixels = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if pixels is None or pixels.shape != (width//2, width) or pixels.dtype != np.uint8:
        raise ValueError(f"Unexpected mask at {path}")
    return pixels


def validate_masks(folder, data, edits, width):
    def mask(name):
        return read_mask(folder, name, width)
    land = mask("land")
    if not np.array_equal(land, generate.expected_land(data["land"].astype(np.uint8) * 255, edits)):
        raise ValueError("Surface moved the reconstructed shoreline")
    ice = mask("ice")
    if "ice" not in edits:
        expected = data["ice"].copy()
        if "deep_ocean" in edits:
            expected[edits["deep_ocean"] >= 128] = False
        if not np.array_equal(ice, expected.astype(np.uint8) * 255):
            raise ValueError("Surface changed the reconstructed ice extent")
    satellite = mask("satellite")
    if np.any(satellite[~data["satellite_support"] | (land == 0)]):
        raise ValueError("Satellite land leaked onto an unsupported pixel")
    cover = mask("ice_cover")
    if np.any(cover > ice) or np.any(cover[land == 0] != ice[land == 0]):
        raise ValueError("Inconsistent shelf or mountain coverage")
    for name in ("new_land", "satellite_support"):
        generate.png(folder / "masks" / (name + ".png"), data[name].astype(np.uint8)*land)
    return round(float(satellite[data["common_land"]].mean()/255), 5)


def bake_batch(job):
    width, ages, workers = job
    cv2.setNumThreads(max(1, 6//workers))
    settings = generate.read_settings()
    start = perf_counter()
    scene = Surfaces(width, settings)
    print(f"Prepared {width} input grid in {perf_counter()-start:.1f}s", flush=True)
    for age in ages:
        t = perf_counter()
        folder = OUT / str(width) / key(age)
        print(f"Rendering {age} BP", flush=True)
        edit_path = EDITS / key(age)
        edits = generate.read_overrides(edit_path, width, extra=("satellite",)) if edit_path.exists() else {}
        data = scene.run.at(age)
        build_recent.validate(age, data, width)
        # No frame number is allocated. Verify against the chosen reconstruction
        # below instead of the modern Blender export used by generate.py.
        generate.bake(folder, width, settings, edits, frame=None, extra_masks=EXTRA,
                      provider=lambda w, s: scene.prepare(age, data))
        share = validate_masks(folder, data, edits, width)
        report = build_recent.measure(age, data)
        del data
        generate.export(folder, settings, frame=key(age), master_width=width)
        timing = scene.run.time_sources(age)
        if "ice_years" in timing:
            timing["thickness_years"] = timing.pop("ice_years")
        report.update(width=width, mean_modern_weight=share, settings=settings, **timing,
                      sources=scene.run.sources, sha256=scene.run.hashes,
                      overrides={p.name:digest(p) for p in sorted(edit_path.glob("*.png"))})
        tmp = folder / "bake.tmp.json"
        tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
        tmp.replace(folder / "bake.json")
        print(f"Verified {age} BP in {perf_counter()-t:.1f}s", flush=True)


def build(ages, width, workers):
    if not ages or width not in (2048, 8192) or not 1 <= workers <= 4:
        raise ValueError("Choose at least one age, a 2K or 8K width and 1 to 4 workers")
    for age in ages:
        key(age)
    verify()
    ages = list(dict.fromkeys(ages))
    workers = min(workers, len(ages))
    if workers == 1:
        bake_batch((width, ages, workers))
    else:
        with ProcessPoolExecutor(workers) as pool:
            list(pool.map(bake_batch, [(width, ages[i::workers], workers) for i in range(workers)]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    schedule = parser.add_mutually_exclusive_group()
    schedule.add_argument("--ages", type=int, nargs="+", default=AGES, help="Integer years BP")
    schedule.add_argument("--all", action="store_true", help="Use all dates in data/recent-frames.json")
    parser.add_argument("--draft", action="store_true", help="Separate 2K masters and medium/low exports")
    parser.add_argument("--workers", type=int, default=1, choices=range(1,5))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--review-only", action="store_true", help="Rebuild the viewer from existing bakes")
    mode.add_argument("--bake-only", action="store_true", help="Render selected dates without replacing the viewer")
    args = parser.parse_args()
    if args.all:
        args.ages = recent_years()
    width = 2048 if args.draft else generate.MASTER_WIDTH
    if not args.review_only:
        build(args.ages, width, args.workers)
    if not args.bake_only:
        import review_recent_surfaces
        review_recent_surfaces.write(width, args.ages)


if __name__ == "__main__":
    main()
