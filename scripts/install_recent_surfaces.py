"""Install recent surfaces, picking IDs and outlines locally from 8K bakes."""
import argparse
import filecmp
import json
from pathlib import Path
import shutil
import tempfile

import cv2
import numpy as np
from PIL import Image

from texture_layout import RECENT, ROOT, recent_years, surface_files, continent_files
from build_event import extend_ids
from generate_continent_outlines import generate_outlines
from recent import DIRECT_END, SEA, SEA_EXTENSION, SEA_STACK, VOLUMES, sea_level
from reference_data import digest


BAKES = ROOT / "texture_generator/output/recent/surfaces/8192"


def continent_maps(folder, key, reference, output):
    # Match the existing LGM convention for assigning the newly exposed shelves.
    land = cv2.imread(str(folder / "masks/land.png"), cv2.IMREAD_UNCHANGED)
    if land is None or land.dtype != np.uint8 or land.shape != (4096, 8192):
        raise ValueError(f"Missing or invalid land mask in {folder}")
    names = [name for name, _ in continent_files(key, "recent")]
    ids, outline = [output / Path(name).name for name in names]
    if not cv2.imwrite(str(ids), extend_ids(reference, land)) or not generate_outlines(ids, outline, 2):
        raise OSError(f"Could not build continent maps in {output}")
    for path, dest in zip((ids, outline), names):
        with Image.open(path) as image:
            if (image.format, image.mode, image.size) != ("PNG", "RGBA", (2048, 1024)):
                raise ValueError(f"Invalid continent map in {path}")
            image.load()
        yield path, ROOT / dest


def validated_files(years, output):
    sea_hash = digest(SEA)
    extensions = [(path.name, digest(path), start) for path, start in
                  ((SEA_EXTENSION, 26000), (SEA_STACK, 100000), (VOLUMES, 100000))]
    reference_path, _ = next(continent_files(1))
    ids = cv2.imread(str(ROOT / reference_path))
    if ids is None or ids.shape != (1024, 2048, 3):
        raise ValueError(f"Invalid modern picking map in {reference_path}")
    reference = None
    files = []
    for year in years:
        key = f"{year:05d}bp"
        folder = BAKES / key
        report = json.loads((folder / "bake.json").read_text(encoding="utf-8"))
        if report["years_bp"] != year or report["width"] != 8192:
            raise ValueError(f"Incorrect source age or master resolution in {folder}")
        # Older approved bakes predate the later tables. Any tables that
        # were used must still match, as must every shared input.
        hashes = report["sha256"].copy()
        for name, expected, start in extensions:
            if (year > start or name in hashes) and hashes.pop(name, None) != expected:
                raise ValueError(f"Incorrect {name} in {folder}")
        if hashes.get(SEA.name) != sea_hash or report["global_curve_m"] != round(sea_level(year), 3):
            raise ValueError(f"Incorrect sea-level inputs in {folder}")
        if (("analogue" in report) != (year > DIRECT_END)
                or (year >= 100000 and report["mean_modern_weight"] != 0
                    and "satellite.png" not in report["overrides"])):
            raise ValueError(f"Incorrect surface provenance in {folder}")
        fingerprint = (report["settings"], hashes)
        if reference is not None and fingerprint != reference:
            raise ValueError(f"Different source data or settings in {folder}")
        reference = fingerprint
        for name, (fmt, mode, width) in surface_files(RECENT, key):
            source = folder / "textures" / Path(name).relative_to(RECENT)
            with Image.open(source) as image:
                if (image.format, image.mode, image.size) != (fmt, mode, (width, width // 2)):
                    raise ValueError(f"Incorrect format, mode or dimensions in {source}")
                image.load()
            files.append((source, ROOT / name))
        files.extend(continent_maps(folder, key, ids, output))
    return files


def install(source, dest):
    if dest.exists() and filecmp.cmp(source, dest, shallow=False):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        shutil.copyfile(source, temp)
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ages", nargs="+", type=int, help="Reinstall selected years BP after retouching")
    parser.add_argument("--check", action="store_true", help="Validate the bakes without copying them")
    args = parser.parse_args()
    years = recent_years()
    if args.ages:
        if not set(args.ages).issubset(years):
            parser.error("Choose dates from data/recent-frames.json")
        years = sorted(set(args.ages))
    with tempfile.TemporaryDirectory() as output:
        files = validated_files(years, Path(output))
        print(f"Verified {len(files)} textures for {len(years)} surface dates.")
        if not args.check:
            changed = sum(install(source, dest) for source, dest in files)
            print(f"Installed {changed} changed textures.")


if __name__ == "__main__":
    main()
