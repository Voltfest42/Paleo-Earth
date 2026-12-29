"""Build a full-timeline contact sheet and an offline, on-demand A/B viewer."""
import argparse
from pathlib import Path
import re

import numpy as np
from PIL import Image

import gallery
import review
from samples import VIEWS
from reference_data import HERE
from frames import frame_id
from timeline import AGES, OUTPUT


def viewpoints():
    config = (HERE.parent / "js/config.js").read_text(encoding="utf-8")
    periods = re.findall(r"name: '([^']+)',\s+start: ([\d.]+),\s+end: ([\d.]+)",
                         config.split("export const GEOLOGIC_PERIODS = [")[1].split("];")[0])
    camera = {age: (lat, lon) for age, (_, lat, lon) in VIEWS.items()}
    # Follow the continents eastward through the Silurian instead of
    # centering the intermediate views over the open ocean.
    camera[415] = (-36, 74)
    keys = sorted(camera)
    latitudes = [camera[a][0] for a in keys]
    longitudes = np.unwrap([camera[a][1] for a in keys], period=360)
    views = {}
    for age in AGES:
        label = next(name for name, start, end in periods if float(start) <= age < float(end)
                     or age == AGES[-1] == float(end))
        lat = round(np.interp(age, keys, latitudes))
        lon = round(np.interp(age, keys, longitudes) + 180) % 360 - 180
        views[age] = ("Last Glacial Maximum", 51, -50) if age == .021 else (label, lat, lon)
    return views


def overview(views):
    board, draw = gallery.sheet(((len(views) + 4)//5) * 302 + 280, "Earth through time",
                                f"{len(views)} reconstructions, including dated events")
    title, subtitle = gallery.font(24, True), gallery.font(22)
    for i, (age, (period, _, _)) in enumerate(views.items()):
        x, y = 66 + i % 5 * 522, 193 + i // 5 * 302
        with Image.open(review.map_path(OUTPUT, frame_id(age), "high", "diffuse")) as img:
            img.draft("RGB", (500, 250))
            board.paste(img.resize((500, 250), Image.Resampling.LANCZOS), (x, y))
        draw.text((x, y+255), f"{age} Ma", font=title, fill=gallery.PALE)
        draw.text((x+500, y+256), period, font=subtitle, fill=gallery.MUTED, anchor="ra")
    board.save(OUTPUT / "overview.jpg", quality=94, subsampling=0)


def globes(views, target):
    """Portable visual index with illustrative lighting on the high-tier triplets."""
    board, draw = gallery.sheet(((len(views)+9)//10)*323+267, "Earth through time", f"{len(views)} views, including dated events")
    title, subtitle = gallery.font(25, True), gallery.font(21)
    scale = review.normal_scales()["new"]
    for i, (age, (period, lat, lon)) in enumerate(views.items()):
        x, y = 65 + i % 10 * 259, 185 + i // 10 * 323
        globe = review.orthographic(review.high_maps(OUTPUT, frame_id(age)), lat, lon, 490, scale)
        board.paste(globe.resize((245, 245), Image.Resampling.LANCZOS), (x+7, y))
        draw.text((x+129, y+245), f"{age} Ma", anchor="ma", fill=gallery.PALE, font=title)
        draw.text((x+129, y+277), period, anchor="ma", fill=gallery.MUTED, font=subtitle)
    board.save(target, quality=94, subsampling=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--globes", type=Path, help="Also write a portable JPEG index of globe views")
    args = parser.parse_args()
    views = viewpoints()
    overview(views)
    review.viewer(OUTPUT, views, timeline=True)
    if args.globes:
        globes(views, args.globes)
