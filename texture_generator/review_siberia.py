"""Create the local basalt comparison, including the app's normal maps and glow."""
import json

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import generate
import review
import study_ash as ash
from build_reconstruction import candidate_path
from frames import frame_key
from reference_data import HERE, digest
from study_siberia import OUTPUT, WEATHER, background


def original(directory, age, tier, key, width, index):
    name = f"textures/surface/deep_time/{tier}/earth_{key}_{width//1024}k_{frame_key(age)}.jpg"
    if age == 250:
        # The installed 250 Ma frame now includes the weathered flows.
        return review.map_path(directory.parent, index, tier, key)
    if age == 255:
        return HERE.parent / name
    return directory / candidate_path(directory, name, index)


def board(height):
    doc = Image.new("RGB", (1600, height), "#050c16")
    draw = ImageDraw.Draw(doc)

    def label(x, y, value, size, color="#e6eef7", **options):
        for file in ("seguisb.ttf", "DejaVuSans.ttf"):
            try:
                font = ImageFont.truetype(file, size)
                break
            except OSError:
                font = ImageFont.load_default(size)
        draw.text((x, y), value, font=font, fill=color, anchor="lm", **options)

    label(38, 38, "PALEO EARTH     /     OFFLINE SURFACE STUDY", 19, "#8fcaff")
    return doc, draw, label


def proof():
    """Fixed-camera counterpart for readers without WebGL."""
    doc, _, label = board(1172)
    label(38, 89, "Siberian Traps   ·   Basalt and weathering", 42)
    cases = [(252, "Original background"), (252, "Overlapping flows"),
             (251, "Patchy ground cover"), (250, "Weathered remnants")]
    for i, (age, caption) in enumerate(cases):
        x, y = 40 + (i % 2)*770, 160 + (i // 2)*500
        base, _, index = background(age)
        layers = []
        for key, width in zip(generate.CHANNELS, generate.TIERS["high"]):
            path = (review.map_path(OUTPUT/f"{age}Ma", index, "high", key) if i else
                    original(base, age, "high", key, width, index))
            with Image.open(path) as image:
                layers.append(np.asarray(image))
        globe = review.orthographic(layers, 57.5, 44, 1250, review.normal_scales()["new"], detail=True)
        label(x, y-15, f"{age} Ma", 27, "#ffcb81" if i else "#9eb8ce")
        label(x+120, y-15, caption, 24)
        doc.paste(globe.resize((750, 450), Image.Resampling.LANCZOS), (x, y+15))
    label(40, 1146, "Same camera at 4K quality. Flow boundaries and the return of ground cover are illustrative.",
          20, "#a9c1d8")
    doc.save(OUTPUT / "comparison.png")


def checked_url(folder, record, tier, key):
    path = review.map_path(folder, record["index"], tier, key)
    if digest(path) != record["output_sha256"][path.relative_to(folder).as_posix()]:
        raise ValueError(f"Changed texture at {path}")
    return review.url(path.read_bytes(), "image/jpeg")


def ash_records():
    if not ash.ASH.exists():
        return {}
    records = {}
    for name in ash.PULSES:
        info = json.loads((ash.ASH / name / "study.json").read_text())
        if (info["variant"] != name or info["rock_sha256"] != digest(ash.ROCK / "study.json")
                or any(digest(ash.ROCK / f"masters/{k}.png") != info["input_masters"][k] for k in ash.CHANNELS)):
            raise ValueError("Rebuild the ash study on the current basalt")
        records[name] = info
    return records


def ash_proof(records):
    """Same camera for the natural surfaces and a key to their blend weights."""
    doc, draw, label = board(1210)
    mint, gold = "#86e1d3", "#ffcb81"
    label(38, 89, "Siberian Traps   ·   Ground ash at 252 Ma", 42)
    camera = (57.5, 48)
    size = 1250
    info = records["regional"]
    cases = [("rock", "Basalt only"), ("key", "Mapped rocks and sample sites"),
             ("regional", "Regional ash"), ("wide", "Wider ash")]
    for i, (name, title) in enumerate(cases):
        x, y = 40 + (i % 2)*770, 175 + (i // 2)*500
        label(x, y-30, title, 25)
        if name == "key":
            continue
        if name in records:
            extent = round(records[name]["reach_km"]/10)*10
            label(x+320, y-30, f"Up to {extent:,} km beyond mapped rocks", 21, mint)
        layers = []
        for key in generate.CHANNELS:
            folder = ash.ASH / name if name in records and key in ash.CHANNELS else ash.ROCK
            with Image.open(review.map_path(folder, info["index"], "high", key)) as source:
                layers.append(np.asarray(source))
        globe = review.orthographic(layers, *camera, size, review.normal_scales()["new"], detail=True)
        if name == "rock":
            reference = globe
        doc.paste(globe.resize((750, 450), Image.Resampling.LANCZOS), (x, y))

    # Forward projection into the detail viewport of review.orthographic.
    def project(lon, lat):
        a = np.deg2rad(camera[0])
        phi, b = np.deg2rad(lon-camera[1]), np.deg2rad(lat)
        east = np.cos(b)*np.sin(phi)
        south = np.sin(a)*np.cos(b)*np.cos(phi) - np.cos(a)*np.sin(b)
        return (np.stack([east, south], axis=-1)*(.462/.245) + [.5, .3])*size - .5

    def paths(mask):
        paths, _ = cv2.findContours(mask.astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for path in paths:
            xx, yy = (path[:, 0] + np.array(info["origin"]) + .5).T * 360 / info["gridWidth"]
            yield np.rint(project(xx-180, 90-yy)).astype("int32")

    diagram = (np.asarray(reference)*.60).astype("uint8")
    for name, color in [("wide", (61, 110, 150)), ("regional", (92, 205, 182))]:
        value = cv2.imread(str(ash.ASH / name / "weight.png"), cv2.IMREAD_GRAYSCALE)
        # Preserve internal gaps by projecting each texel, including holes.
        yy, xx = np.where(value >= round(255*info["threshold"]))
        lon = (xx + info["origin"][0] + .5)*360/info["gridWidth"] - 180
        lat = 90 - (yy + info["origin"][1] + .5)*360/info["gridWidth"]
        px, py = np.rint(project(lon, lat)).astype(int).T
        if np.any((px < 0) | (px >= size) | (py < 0) | (py >= diagram.shape[0])):
            raise ValueError("Ash extends beyond the comparison map")
        layer = np.zeros(diagram.shape[:2], np.uint8)
        layer[py, px] = 1
        diagram[cv2.dilate(layer, np.ones((2, 2), np.uint8)) > 0] = color
    cv2.polylines(diagram, list(paths(ash.crop("outline") >= 128)), True, (255, 203, 129), 3, cv2.LINE_AA)
    doc.paste(Image.fromarray(diagram).resize((750, 450), Image.Resampling.LANCZOS), (810, 175))
    for name, coords in info["sites"].items():
        x, y = np.rint(project(*coords)*750/size).astype(int) + [810, 175]
        dx = -94 if name == "Kotuy" else 36
        draw.line((x, y, x + np.sign(dx)*30, y-59), "#f0eee3", 2)
        draw.ellipse((x-6, y-6, x+6, y+6), "white", "#050c16", 2)
        label(x+dx, y-70, name, 22, stroke_width=3, stroke_fill="#0b1520")
    draw.rectangle((810, 573, 1559, 624), "#0e1c2a")
    for x, color, title in [(831, gold, "Rock outline"), (1013, mint, "Regional"), (1160, "#629dd0", "Wider only")]:
        draw.rectangle((x, 592, x+14, 606), color)
        label(x+24, 598, title, 19)
    length = round(500*750*.462/(6371*.245))
    draw.line((1325, 599, 1325+length, 599), "#dde9f6", 3)
    label(1450, 598, "500 km", 18)
    label(40, 1150, "Colour shows where the ash blend reaches 10%. Distances describe the two illustrations, not measured fallout limits.",
          20, "#b8cfe1")
    label(40, 1182, "Samples from Black et al. (2015), table 2   ·   Rock outline from Johansson et al. (2018)   ·   PALEOMAP reconstruction",
          18, "#8cabc5")
    doc.save(OUTPUT / "ash-comparison.png")


def build():
    # Keep the original JPEG bytes. A classic script per tier works offline
    # without fetch permissions or a running server.
    assets = OUTPUT / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    views = {}
    deposits = ash_records()
    for age in (255, *WEATHER):
        base, _, index = background(age)
        study = OUTPUT / f"{age}Ma"
        if age in WEATHER:
            record = json.loads((study / "study.json").read_text())
            if (record["ma"], record["index"], record["weather"]) != (age, index, WEATHER[age]):
                raise ValueError(f"Rebuild the {age} Ma basalt study")
            views[age] = dict(**record["view"], url=review.url((study/"outline.png").read_bytes(), "image/png"))
        if age == 252 and deposits:
            views[age]["ash"] = True
        for tier, widths in generate.TIERS.items():
            maps = {"base": {}, "rock": {}}
            for key, width in zip(generate.CHANNELS, widths):
                source = original(base, age, tier, key, width, index)
                maps["base"][key] = review.url(source.read_bytes(), "image/jpeg")
                if age in WEATHER:
                    maps["rock"][key] = checked_url(study, record, tier, key)
            if age == 252:
                for name, info in deposits.items():
                    maps[name] = {k: checked_url(ash.ASH / name, info, tier, k) for k in ash.CHANNELS}
            (assets/f"{age}-{tier}.js").write_text(f"window.siberia({age},'{tier}',{json.dumps(maps)});")
    imports, license_text = review.renderer(regions=True)
    html = (HERE / "siberia.template.html").read_text(encoding="utf-8")
    page = html.replace("__IMPORTS__", imports).replace("__LICENSE__", license_text)
    target = OUTPUT / "review.html"
    target.write_text(page.replace("__VIEWS__", json.dumps(views)), encoding="utf-8")
    proof()
    if deposits:
        ash_proof(deposits)
    print(f"Open {target}")


if __name__ == "__main__":
    build()
