"""Rebuild the local time-slice gallery from the exported high-tier textures."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from reference_data import HERE
import review
from samples import OUTPUT, VIEWS

BG = "#050c16"
PALE = "#eaf3fa"
MUTED = "#a3b8c9"
ACCENT = "#91e2d3"


def font(px, bold=False):
    for name in (("segoeuisb.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            pass
    return ImageFont.load_default(size=px)


def globe(age, original=False):
    directory = (OUTPUT / f"{age}Ma" if age else review.OUTPUT) if not original else HERE.parent
    maps = review.high_maps(directory, age // 5 + 1, original)
    scale = review.normal_scales()["current" if original else "new"]
    return review.orthographic(maps, *VIEWS[age][1:], 1130, scale)


def sheet(height, title, caption):
    board = Image.new("RGB", (2720, height), BG)
    draw = ImageDraw.Draw(board)
    draw.text((64, 34), "PALEOEARTH     /     SURFACE STUDIES", font=font(23, True), fill=ACCENT)
    draw.text((62, 70), title, font=font(53, True), fill=PALE)
    draw.text((2652, 96), caption, anchor="ra", font=font(27), fill=MUTED)
    for y in [161, height - 79]:
        draw.line((66, y, 2654, y), fill="#26394c", width=2)
    draw.text((66, height-56), "Scotese & Wright PaleoDEM    /    PALEOMAP    /    NASA Blue Marble    /    GEBCO    /    NOAA",
              font=font(23), fill=MUTED)
    draw.text((2652, height-56), "Illustrative reconstructions    /    High quality", font=font(23), fill=MUTED, anchor="ra")
    return board, draw


def normal_study():
    """Compare normals on an identical surface with the same camera and light."""
    board, draw = sheet(1490, "Mountain relief", "Fixed color and lighting     /     Approximate diffuse shading")
    scales = review.normal_scales()
    cases = [("Attenuated", scales["current"]), ("Previous", 1.0), ("Updated", scales["new"])]
    for col, (title, scale) in enumerate(cases):
        x = 70 + 868 * col
        draw.text((x, 187), title, font=font(31, True), fill=ACCENT if col==2 else PALE)
        draw.text((x+840, 192), f"4K    /    {scale:.1f}", font=font(28), anchor="ra", fill=MUTED)
    for row, age in enumerate((0, 305)):
        name = VIEWS[age][0]
        lat, lon = review.MOUNTAINS[age]
        folder = OUTPUT / f"{age}Ma" if age else review.OUTPUT
        frame = age // 5 + 1
        maps = review.high_maps(folder, frame)
        y = 247 + 585 * row
        for col, (_, scale) in enumerate(cases):
            crop = review.orthographic(maps, lat, lon, 840, scale, detail=True)
            board.paste(crop, (70 + col*868, y))
        draw.text((70, y+515), f"{age} Ma    /    {name}", font=font(26, True), fill=PALE)
    board.save(OUTPUT / "normal-comparison.jpg", quality=97, subsampling=0)


def focus_viewer(age, path):
    """Single-file inspection at the real High setting, with fixed views for non-WebGL previews."""
    folder = OUTPUT / f"{age}Ma" if age else review.OUTPUT
    frame = age // 5 + 1
    scales = review.normal_scales()
    def still(maps, scale):
        return review.webp(review.orthographic(maps, *review.MOUNTAINS[age], 1000, scale, detail=True), 94)
    original = still(review.high_maps(HERE.parent, frame, True), scales["current"])
    updated = review.high_maps(folder, frame)
    with Image.open(review.map_path(folder, frame, "medium", "normal")) as image:
        previous = [updated[0], np.asarray(image.convert("RGB")), updated[2]]
    stills = {age: {"current": original, "updated": still(updated, scales["new"]),
                    "unity": still(updated, 1.0),
                    "size": still(updated, scales["current"]), "strength": still(previous, scales["new"]),
                    "previous": still(previous, scales["current"])}}
    review.viewer(OUTPUT, {age: VIEWS[age]}, age, portable_path=path, stills=stills, focus=True)


def posters():
    stills = {}
    overview, label = sheet(1800, "Earth through time", "Ma = million years ago     /     Cloud-free views")
    pairs, compare = sheet(2896, "Original and reconstructed surfaces", "Same camera and lighting within each pair")
    for col in range(4):
        compare.text((370+660*col, 194), "ORIGINAL" if col % 2 == 0 else "PROTOTYPE",
                     font=font(24, True), fill=MUTED if col % 2 == 0 else ACCENT, anchor="ma")
    for i, (age, (name, _, _)) in enumerate(VIEWS.items()):
        title = f"{age} Ma"
        print(title, name, flush=True)
        current = globe(age)
        x, y = 40 + (i % 4) * 660, 182 + (i // 4) * 762
        overview.paste(current.resize((660, 660), Image.Resampling.LANCZOS), (x, y))
        label.text((x+330, y+658), title, font=font(29, True), anchor="ma", fill=ACCENT)
        label.text((x+330, y+697), name, font=font(34), anchor="ma", fill=PALE)
        x, y = 40 + (i % 2) * 1320, 238 + (i // 2) * 643
        stills[age] = {}
        for j, view in enumerate([globe(age, True), current]):
            pairs.paste(view.resize((570, 570), Image.Resampling.LANCZOS), (x+45+660*j, y))
            stills[age][("current", "new")[j]] = review.webp(
                view.resize((480, 480), Image.Resampling.LANCZOS), 84)
        compare.text((x+660, y+566), title + "    /    " + name, font=font(31, True), anchor="ma", fill=PALE)
    compare.line((1360, 191, 1360, 2772), fill="#26394c", width=2)
    overview.save(OUTPUT / "overview.jpg", quality=96, subsampling=0)
    pairs.save(OUTPUT / "comparison.jpg", quality=96, subsampling=0)
    return stills


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portable", type=Path, help="Also write a standalone 1K preview to this new HTML file")
    parser.add_argument("--focus-age", type=int, choices=VIEWS, help="Use one full-resolution age for --portable")
    args = parser.parse_args()
    if args.portable and (args.portable.suffix.lower() != ".html" or args.portable.exists()):
        parser.error("Choose a new .html filename for the portable preview")
    if args.focus_age is not None and not args.portable:
        parser.error("--focus-age requires --portable")
    stills = posters()
    normal_study()
    review.viewer(OUTPUT, VIEWS, 305, stills=stills)
    if args.focus_age is not None:
        focus_viewer(args.focus_age, args.portable)
    elif args.portable:
        review.viewer(OUTPUT, VIEWS, 305, portable_path=args.portable, stills=stills)
