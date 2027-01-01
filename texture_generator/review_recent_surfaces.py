"""Assemble the local, on-demand Quaternary surface comparison."""
import json

import cv2
import numpy as np
from PIL import Image

from build_recent_surfaces import OUT, key, read_mask, tiers
from generate import CHANNELS, TIERS
from frames import frame_key
from reference_data import HERE
from review import renderer, url, normal_scales

APP = HERE.parent / "textures/surface/deep_time"


def pack(root, slug, quality, texture_dir, suffix):
    images = {}
    for channel, size in zip(CHANNELS, TIERS[quality]):
        path = texture_dir / quality / f"earth_{channel}_{size//1024}k_{suffix}.jpg"
        with Image.open(path) as im:
            if im.size != (size, size//2) or im.format != "JPEG":
                raise ValueError(f"Unexpected map size or format at {path}")
            im.load()
        images[channel] = url(path.read_bytes(), "image/jpeg")
    write_pack(root, f"{slug}-{quality}", images)


def write_pack(root, name, images):
    target = root / "review-assets" / (name + ".js")
    tmp = target.with_suffix(".tmp.js")
    tmp.write_text(f"window.recentMaps({json.dumps(name)},{json.dumps(images)});\n", encoding="utf-8")
    tmp.replace(target)


def compare_steps(root, records):
    """Compare equal-resolution exports with the old jump on the same scale."""
    def read(path):
        image = cv2.imread(str(path))
        if image is None or image.shape != (1024, 2048, 3):
            raise ValueError(f"Expected a medium-tier diffuse at {path}")
        return image

    weights = np.sin((np.arange(1024) + .5) * np.pi/1024)
    def difference(a,b):
        return round(float(np.average(cv2.absdiff(a,b).mean(axis=(1,2)), weights=weights)), 4)

    today = read(APP / f"medium/earth_diffuse_2k_{frame_key(0)}.jpg")
    lgm = read(APP / f"medium/earth_diffuse_2k_{frame_key(.021)}.jpg")
    report = {"metric": "Mean absolute change in 8-bit RGB, weighted by spherical area, 2048 x 1024",
              "app_today_to_app_21000": difference(today, lgm), "steps": []}
    previous = None
    for record in records:
        slug = record["slug"]
        current = read(root / slug / "textures/medium" / f"earth_diffuse_2k_{slug}.jpg")
        entry = dict(record, change_from_previous=difference(previous, current) if previous is not None else None)
        if record["age"] == 0:
            report["app_today_to_preview_today"] = difference(today,current)
        report["steps"].append(entry)
        previous = current
    (root / "review.json").write_text(json.dumps(report,indent=2),encoding="utf-8")


def write(width, ages):
    ids = sorted(set(ages))
    if not ids:
        raise ValueError("No dates selected")
    root = OUT / str(width)
    (root / "review-assets").mkdir(exist_ok=True, parents=True)
    records = []
    for age in ids:
        slug = key(age)
        directory = root / slug
        record = json.loads((directory / "bake.json").read_text(encoding="utf-8"))
        if record["years_bp"] != age or record["width"] != width:
            raise ValueError(f"Wrong bake for {age} BP")
        records.append(dict(slug=slug, age=age, sea=record["global_curve_m"],
                            modern=record["mean_modern_weight"], estimated="analogue" in record))
        for quality in tiers(width):
            pack(root, slug, quality, directory / "textures", slug)
        masks = {}
        for name in ("satellite", "ice_cover", "new_land"):
            arr = read_mask(directory, name, width)
            small = cv2.resize(arr, (2048,1024), interpolation=cv2.INTER_AREA)
            ok, encoded = cv2.imencode(".png", small, [cv2.IMWRITE_PNG_COMPRESSION, 5])
            if not ok:
                raise ValueError(f"Cannot encode {name}")
            masks[name] = url(encoded.tobytes(), "image/png")
        write_pack(root, slug + "-masks", masks)
    for slug, suffix in (("app-now",frame_key(0)), ("app-lgm",frame_key(.021))):
        for quality in tiers(width):
            pack(root, slug, quality, APP, suffix)
    compare_steps(root, records)
    imports, license_text = renderer()
    template = (HERE / "recent_surface.template.html").read_text(encoding="utf-8")
    page = template.replace("__IMPORTS__", imports).replace("__LICENSE__", license_text)
    page = page.replace("__RECORDS__", json.dumps(records)).replace("__TIERS__", json.dumps(tiers(width)))
    page = page.replace("__STRENGTH__", json.dumps(normal_scales()["new"]))
    path = root / "review.html"
    path.write_text(page, encoding="utf-8")
    print(f"Verified {len(ids)} dates. Open {path}")
