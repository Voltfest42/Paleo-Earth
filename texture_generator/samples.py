"""Bake selected reconstruction ages, away from the modern reference and live assets."""
import argparse
from functools import partial
import json
import time

import cv2

import generate
import paleoland
from frames import frame_id
from reference_data import HERE

OUTPUT = HERE / "output/samples"
# Age in Ma, label and suggested geographic focus (latitude, longitude).
VIEWS = {
    0: ("Modern Earth", 9, 18),
    50: ("Eocene", 23, 55),
    100: ("Cretaceous", -6, -26),
    250: ("Early Triassic", 11, 12),
    305: ("Late Carboniferous", -30, -5),
    390: ("Devonian", -25, -24),
    445: ("Late Ordovician", -43, 172),
    540: ("Cambrian boundary", -31, -157),
}
AGES = tuple(a for a in VIEWS if a)


def bake_age(age, draft=False, export_only=False):
    started = time.perf_counter()
    if age not in AGES:
        raise ValueError(f"No reviewed recipe for {age} Ma")
    frame = frame_id(age)
    settings = generate.read_settings()
    width = 2048 if draft else generate.MASTER_WIDTH
    directory = (OUTPUT / "draft" if draft else OUTPUT) / f"{age}Ma"
    print(f"{age} Ma / frame {frame}", flush=True)
    if not export_only:
        files = paleoland.provenance(age)
        edits = generate.read_overrides(HERE / f"overrides/{age}Ma", width)
        generate.bake(directory, width, settings, edits, frame=frame,
                      provider=partial(paleoland.prepare, age))
        record = {"age_ma": age, "frame": frame, "width": width, "settings": settings,
                  "overrides": sorted(edits), "input_sha256": files,
                  "ice_margin": "PALEOMAP interpretation" if age in paleoland.SHEETS else "none",
                  "cover": "Illustrative reconstruction. Sea ice and snow are annual proxies."}
        (directory / "bake.json").write_text(json.dumps(record, indent=2) + "\n")
    if not draft:
        generate.export(directory, settings, frame)
    print(f"{age} Ma finished in {time.perf_counter()-started:.1f} s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ages", type=int, nargs="+", choices=AGES, default=AGES)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--draft", action="store_true", help="Produce 2K proofs in a separate directory")
    mode.add_argument("--export-only", action="store_true", help="Rebuild the JPEGs from staged masters")
    args = parser.parse_args()
    cv2.setNumThreads(5)
    for age in args.ages:
        bake_age(age, args.draft, args.export_only)


if __name__ == "__main__":
    main()
