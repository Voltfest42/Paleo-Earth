"""Compare the material study with the previous full-resolution timeline."""
import argparse
import io
import json
from pathlib import Path

from PIL import Image

import review
from reference_data import HERE
from review_timeline import viewpoints
from timeline import STUDY, STUDY_AGES

BASELINE = STUDY / "baseline"
LOCATIONS = {"desert": (-24, -15), "forest": (39, 112)}


def portable(path):
    """Keep 4K detail at native pixel scale in a small offline comparison."""
    data = {}
    for age in STUDY_AGES:
        pair = {}
        for folder in (BASELINE, STUDY):
            frame = age // 5 + 1
            if age == 65:
                image = review.map_path(folder, frame, "medium", "diffuse")
                pair.setdefault("climate", []).append(review.url(image.read_bytes(), "image/jpeg"))
                continue
            with Image.open(review.map_path(folder, frame, "high", "diffuse")) as im:
                for name, (lat, lon) in LOCATIONS.items():
                    x = round((lon + 180) * im.width / 360)
                    y = round((90 - lat) * im.height / 180)
                    crop = im.crop((x-336, y-202, x+336, y+202))
                    buffer = io.BytesIO()
                    crop.save(buffer, "WEBP", lossless=True, method=2)
                    pair.setdefault(name, []).append(review.url(buffer.getvalue(), "image/webp"))
        data[age] = pair
    html = (HERE / "sequence.template.html").read_text(encoding="utf-8")
    path.write_text(html.replace("__DATA__", json.dumps(data)), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portable", type=Path, help="Also write a standalone flat map comparison")
    args = parser.parse_args()
    views = {a: v for a, v in viewpoints().items() if a in STUDY_AGES}
    review.viewer(STUDY, views, initial=195, baseline=BASELINE)
    if args.portable:
        portable(args.portable)
