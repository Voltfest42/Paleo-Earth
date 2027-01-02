"""Render the complete PaleoEarth timeline without changing the app's textures."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stdout
from functools import partial
import json
import time

import cv2

import generate
import kpg
from frames import BASE_AGES as AGES, FRAMES, frame_id, parse_age
import paleoland
from reference_data import HERE, WORK, verify

OUTPUT = HERE / "output/timeline"
STUDY = HERE / "output/sequence"
STUDY_AGES = (65, *range(190, 236, 5))

_noise_maps = {}


def bake(age, export_only=False, output=OUTPUT):
    cv2.setNumThreads(2)
    start = time.perf_counter()
    directory = output / f"{age}Ma"
    directory.mkdir(parents=True, exist_ok=True)
    frame = frame_id(age)
    glacial = FRAMES[age]["source"] == "lgm"
    width = generate.MASTER_WIDTH
    settings = generate.read_settings()
    metadata = directory / "bake.json"
    coast = WORK / f"blender_edits/sealevel/earth_sealevel_mask_8k_{frame}.png"
    if not glacial and not coast.is_file():
        raise FileNotFoundError(coast)
    with (directory / "render.log").open("w") as log, redirect_stdout(log):
        if export_only:
            record = json.loads(metadata.read_text())
            settings = record["settings"]
        else:
            edits = generate.read_overrides(HERE / f"overrides/{age}Ma", width)
            record = dict(age_ma=age, frame=frame, width=width, settings=settings,
                          overrides=sorted(edits))
            if glacial:
                import lgm
                record.update(lgm.provenance())
                provider = lgm.prepare
            elif age:
                record["land_albedo"] = "layered-4d-v1"
                record["input_sha256"] = paleoland.provenance(age)
                record["temperature_ma"] = paleoland.temperature_ages(age)
                record["ice_atlas_ma"] = paleoland.ICE_SOURCES.get(age, ())
                record["ice_margin"] = "PALEOMAP interpretation" if age in paleoland.SHEETS else "none"
                provider = partial(paleoland.prepare, age, noise_maps=_noise_maps)
            else:
                verify()
                record["reference"] = "sources.sha256"
                provider = generate.prepare
            if age == 65:
                record["input_sha256"].update(kpg.sources(age))
            generate.bake(directory, width, settings, edits, frame=frame, provider=provider,
                          finish=kpg.decorate if age == 65 else None)
        generate.export(directory, settings, frame, texture_root=output / "textures")
        temp = metadata.with_suffix(".tmp")
        temp.write_text(json.dumps(record, indent=2) + "\n")
        temp.replace(metadata)
    return time.perf_counter() - start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ages", type=parse_age, nargs="+", choices=AGES)
    parser.add_argument("--study", action="store_true", help="Stage 65 and 190-235 Ma in output/sequence")
    parser.add_argument("--jobs", type=int, default=1, help="Concurrent bakes, several GB per worker")
    parser.add_argument("--export-only", action="store_true", help="Use the timeline's existing masters")
    args = parser.parse_args()
    ages = args.ages or (STUDY_AGES if args.study else AGES)
    output = STUDY if args.study else OUTPUT
    start = time.perf_counter()
    failures = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        tasks = {pool.submit(bake, a, args.export_only, output): a for a in dict.fromkeys(ages)}
        for i, task in enumerate(as_completed(tasks), 1):
            age = tasks[task]
            try:
                result = f"{task.result():.1f}s"
            except Exception as error:
                failures.append(age)
                result = f"ERROR {error!r}"
            print(f"[{i}/{len(tasks)}] {age} Ma {result} ({time.perf_counter()-start:.1f}s elapsed)",
                  flush=True)
    if failures:
        raise SystemExit(f"Retry failed ages with --ages {' '.join(map(str, failures))}")


if __name__ == "__main__":
    main()
