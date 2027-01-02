"""Verify the complete staged set and write a per-frame inventory."""
import argparse
import csv
import json
import sys

import cv2
import numpy as np
from PIL import Image

import generate
import kpg
import paleoland
import review
from reference_data import HERE, WORK
from frames import FRAMES, frame_id, parse_age
from timeline import AGES, OUTPUT


def check(age, output=OUTPUT):
    directory = output / f"{age}Ma"
    frame = frame_id(age)
    glacial = FRAMES[age]["source"] == "lgm"
    width = generate.MASTER_WIDTH
    record = json.loads((directory / "bake.json").read_text())
    if (record["age_ma"], record["frame"], record["width"]) != (age, frame, width):
        raise ValueError(f"Incorrect frame metadata at {directory}")
    if record["settings"] != generate.read_settings():
        raise ValueError(f"Settings mismatch at {directory}")

    # Decode the entire master, including the last scanline, before sampling.
    for channel in generate.CHANNELS:
        image = generate.read_master(directory, channel, width)
        if channel == "normal":
            vectors = image[::5, ::5].astype(np.float32) / 32767.5 - 1
            if np.max(np.abs(np.linalg.norm(vectors, axis=-1) - 1)) > 3e-5:
                raise ValueError(f"Invalid tangent normals at {directory}")
        if image.min() == image.max():
            raise ValueError(f"Empty {channel} at {directory}")
        del image
        for tier, widths in generate.TIERS.items():
            path = review.map_path(output, frame, tier, channel)
            w = widths[generate.CHANNELS.index(channel)]
            with Image.open(path) as jpeg:
                if (jpeg.format, jpeg.size, jpeg.mode) != (
                        "JPEG", (w, w // 2), "L" if channel == "roughness" else "RGB"):
                    raise ValueError(f"Wrong format or resolution at {path}")
                jpeg.load()

    coast = WORK / f"blender_edits/sealevel/earth_sealevel_mask_8k_{frame}.png"
    if glacial:
        import lgm
        from topography import elevation
        if record["input_sha256"] != lgm.provenance()["input_sha256"]:
            raise ValueError("Glacial input changed since bake")
        land = (elevation(age) > 0).astype(np.uint8) * 255
    else:
        land = cv2.imread(str(coast), cv2.IMREAD_GRAYSCALE)
    if land is None:
        raise FileNotFoundError(coast)
    edits = generate.read_overrides(generate.EDITS.parent / f"{age}Ma", width)
    if ("deep_ocean" in edits) != ("deep_ocean" in record["overrides"]):
        raise ValueError(f"Ocean override changed since bake at {directory}")
    land = generate.expected_land(land, edits, age)
    ocean = edits.get("deep_ocean")
    totals = {}
    for name in generate.MASKS:
        path = directory / "masks" / (name + ".png")
        mask = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if mask is None or mask.shape != (width // 2, width) or mask.dtype != np.uint8:
            raise ValueError(f"Invalid mask at {path}")
        if name == "land" and not np.array_equal(mask, land):
            raise ValueError(f"Coastline mismatch at {path}")
        if ocean is not None and cv2.countNonZero(cv2.bitwise_and(mask, ocean)):
            raise ValueError(f"Material remaining inside deep ocean at {path}")
        if name == "sea_ice" and cv2.countNonZero(cv2.bitwise_and(mask, land)):
            raise ValueError(f"Sea ice on land at {path}")
        if name == "ice" and name not in record["overrides"]:
            if bool(mask.any()) != (glacial or age == 0 or age in paleoland.SHEETS):
                raise ValueError(f"Unexpected ice coverage at {path}")
        if name == "vegetation" and name not in record["overrides"] and age >= 445 and mask.any():
            raise ValueError(f"Unexpected vegetation at {path}")
        totals[name + "_mean"] = round(float(mask.mean()) / 255, 6)
    if age == 65 and record.get("temperature_ma") != [60, 70]:
        raise ValueError(f"65 Ma requires a background climate rebake at {directory}")
    if age == 65 and not kpg.sources(age).items() <= record["input_sha256"].items():
        raise ValueError("Rebuild the 65 Ma surface with the current Deccan outline")
    temps = record["climate"] if glacial else " / ".join(map(str, paleoland.temperature_ages(age)))
    atlas = record["terrain"] if glacial else " / ".join(map(str, paleoland.ICE_SOURCES.get(age, ())))
    return dict(frame=frame, age_ma=age, temperature_ma=temps, ice_atlas_ma=atlas, **totals)


def inventory(rows):
    rows = sorted(rows, key=lambda row: row["age_ma"])
    if tuple(row["age_ma"] for row in rows) != AGES:
        raise ValueError("An inventory requires every scheduled age")
    target = OUTPUT / "inventory.csv"
    with target.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Verified {len(rows)} texture sets. Inventory at {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ages", type=parse_age, nargs="+", choices=AGES)
    parser.add_argument("--install", action="store_true", help="Install the selected background surfaces after checks")
    args = parser.parse_args()
    if args.install:
        if not args.ages:
            parser.error("Choose the reviewed dates with --ages")
        if 250 in args.ages:
            parser.error("Use install_siberia.py to retain the weathered flows at 250 Ma")
    cv2.setNumThreads(2)
    rows = []
    for age in sorted(set(args.ages or AGES)):
        rows.append(check(age))
        print(f"Checked {age} Ma", flush=True)
    if len(rows) == len(AGES):
        inventory(rows)
    if args.install:
        sys.path.insert(0, str(HERE.parent / "scripts"))
        from texture_layout import install, staged_surfaces
        for row in rows:
            age = row["age_ma"]
            count = sum(install(OUTPUT / src, HERE.parent / path) for src, path, _ in staged_surfaces(age))
            print(f"Installed {count} changed surface textures at {age} Ma")


if __name__ == "__main__":
    main()
