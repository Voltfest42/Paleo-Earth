"""Create a static proof and a double-click viewer. No local server needed."""
import base64
import io
import json
import re

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from reference_data import HERE
from frames import FRAMES, frame_id
from generate import CHANNELS, TIERS

OUTPUT = HERE / "output/0Ma"
LEGACY_TIERS = {"high": (4096, 2048, 2048), "medium": (2048, 1024, 1024), "low": (1024, 1024, 1024)}
PREVIOUS_TIER = {"high": "medium", "medium": "low"}
MOUNTAINS = {0: (37, 74), 50: (52, -102), 100: (46, 87), 250: (58, 65),
             305: (-5, 8), 390: (-8, -4), 445: (23, 16), 540: (-48, 132)}


def normal_scales():
    """Keep the still renders and the interactive strength choices in sync with Three.js."""
    config = (HERE.parent / "js/config.js").read_text(encoding="utf-8")
    return {key: float(re.search(rf"export const {name} = ([0-9.]+);", config)[1])
            for key, name in (("current", "LEGACY_NORMAL_MAP_SCALE"), ("new", "NORMAL_MAP_SCALE"))}


def map_path(folder, frame, quality, channel, original=False):
    widths = (LEGACY_TIERS if original else TIERS)[quality]
    width = widths[CHANNELS.index(channel)]
    root = folder / "textures"
    if original:
        root = root / "surface_legacy"
    return root / quality / f"earth_{channel}_{width//1024}k_{frame}.jpg"


def high_maps(folder, frame, original=False):
    maps = []
    for channel in CHANNELS:
        with Image.open(map_path(folder, frame, "high", channel, original)) as image:
            maps.append(np.asarray(image.convert("L" if channel == "roughness" else "RGB")))
    return maps


def url(data, mime="text/javascript"):
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def renderer(frames=None, *, regions=False):
    """Include the app renderer and the pinned dependencies for offline use."""
    js = HERE.parent / "js"
    vendor = HERE / "vendor/three-r168"
    globe = (js / "globe.js").read_text(encoding="utf-8").replace("'./config.js'", "'review-config'")
    config = (js / "config.js").read_text(encoding="utf-8")
    end = None if regions else config.index("export const GEOLOGIC_PERIODS")
    config = config[config.index("export const MIN_MA"):end]
    config += "\nconfigureFrames(" + json.dumps(list(FRAMES.values()) if frames is None else frames) + ");"
    imports = {"three": url((vendor / "three.module.min.js").read_bytes()),
               "three/addons/controls/OrbitControls.js": url((vendor / "OrbitControls.js").read_bytes()),
               "review-config": url(config.encode()), "review-globe": url(globe.encode())}
    if regions:
        timeline = (js / "timeline.js").read_text(encoding="utf-8").replace("'./config.js'", "'review-config'")
        module = (js / "regions.js").read_text(encoding="utf-8").replace("'./timeline.js'", "'review-timeline'")
        module = module.replace("'./config.js'", "'review-config'")
        imports["review-timeline"] = url(timeline.encode())
        imports["review-regions"] = url((module + "\nexport {readMask};").encode())
    return json.dumps({"imports": imports}), (vendor / "LICENSE").read_text(encoding="utf-8")


def webp(image, quality):
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=quality)
    return url(buffer.getvalue(), "image/webp")


def textures(age, staged, quality, portable, *, baseline=None):
    """Build one A/B pair. Only the separate portable edition recompresses maps."""
    frame = frame_id(age)
    pair = {}
    for name, folder in (("current", baseline or HERE.parent), ("new", staged)):
        maps = {}
        for channel in CHANNELS:
            original = name == "current" and baseline is None
            source_id = FRAMES[age].get("borderSource", frame) if original else frame
            path = map_path(folder, source_id, quality, channel, original=original)
            if portable:
                with Image.open(path) as image:
                    maps[channel] = webp(image, 90)
            else:
                maps[channel] = url(path.read_bytes(), "image/jpeg")
        if baseline is None and name == "new" and quality in PREVIOUS_TIER:
            # The next smaller normal is the previous prototype export at
            # this tier. Keep the same color and roughness for a fair test.
            previous = map_path(folder, frame, PREVIOUS_TIER[quality], "normal")
            maps["previousNormal"] = url(previous.read_bytes(), "image/jpeg")
        pair[name] = maps
    return pair


def viewer(output=OUTPUT, views=None, initial=0, *, portable_path=None, stills=None, focus=False,
           timeline=False, baseline=None):
    """Build the offline viewer. Load full-timeline pairs on demand at every tier."""
    views = views or {0: ("Modern Earth", 10, 18)}
    portable = portable_path is not None
    if focus and (not portable or len(views) != 1):
        raise ValueError("A full-resolution portable study needs exactly one age")
    target = portable_path if portable else output / "review.html"
    assets = output / "review-assets"
    embedded = {}
    if not portable:
        assets.mkdir(exist_ok=True, parents=True)
    for age in views:
        staged = output if timeline or baseline else (output / f"{age}Ma" if age else OUTPUT)
        qualities = ("medium", "high")
        if timeline and age != initial:
            frame = frame_id(age)
            embedded[age] = {
                "current": {"diffuse": "../../../" + map_path(
                    HERE.parent, FRAMES[age].get("borderSource", frame), "low", "diffuse", True).relative_to(HERE.parent).as_posix()},
                "new": {"diffuse": map_path(output, frame, "low", "diffuse").relative_to(output).as_posix()}
            }
            qualities = TIERS
        else:
            embedded[age] = textures(age, staged, "high" if focus else "low", portable and not focus,
                                     baseline=baseline)
        if not portable:
            for quality in qualities:
                key = f"{age}-{quality}"
                data = json.dumps(textures(age, staged, quality, False, baseline=baseline))
                (assets / f"{key}.js").write_text(
                    f'window.paleoPair("{key}",{data});\n', encoding="utf-8")
    imports, license_text = renderer()
    html = (HERE / "review.template.html").read_text(encoding="utf-8")
    html = html.replace("__IMPORTS__", imports).replace("__LICENSE__", license_text)
    html = html.replace("__VIEWS__", json.dumps(views)).replace("__INITIAL__", str(initial))
    html = html.replace("__SCALES__", json.dumps(normal_scales()))
    html = html.replace("__MOUNTAINS__", json.dumps(MOUNTAINS))
    html = html.replace("__FOCUS__", json.dumps(focus))
    html = html.replace("__STUDY__", json.dumps(baseline is not None))
    html = html.replace("__PORTABLE__", json.dumps(portable)).replace("__STILLS__", json.dumps(stills or {}))
    html = html.replace("__IMAGES__", json.dumps(embedded))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")


def orthographic(maps, latitude, longitude, size, normal_scale, *, detail=False):
    """Illustrative render. The HTML viewer has the actual app lighting."""
    axis = (np.arange(size, dtype=np.float32) - (size - 1) / 2) / (size * .462)
    if detail:
        # Crop near the centre of the zoomed globe, at about two screen
        # pixels per 4K texel. Keep the same angular window for both maps.
        axis *= .245
    x, y = np.meshgrid(axis, -axis[size//5:size-size//5] if detail else -axis)
    r = np.hypot(x, y)
    z = np.sqrt(np.maximum(0, 1 - r*r))
    a = np.deg2rad(np.float32(latitude))
    lat = np.arcsin(np.clip(y * np.cos(a) + z * np.sin(a), -1, 1))
    phi = np.arctan2(x, z * np.cos(a) - y * np.sin(a))
    u = (np.rad2deg(phi) + longitude + 180) / 360
    v = .5 - np.rad2deg(lat) / 180

    def lookup(img):
        h, w = img.shape[:2]
        return cv2.remap(img, u*w - .5, np.clip(v*h - .5, 0, h-1), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_WRAP).astype(np.float32) / 255

    albedo, n, rough = (lookup(m) for m in maps)
    nx, ny, nz = cv2.split(n * 2 - 1)
    # Transform the normal perturbation into the camera frame.
    east = np.cos(phi), np.sin(a)*np.sin(phi), -np.cos(a)*np.sin(phi)
    north = (y*east[2] - z*east[1], z*east[0] - x*east[2], x*east[1] - y*east[0])
    nx, ny = normal_scale*nx/np.maximum(.05, nz), normal_scale*ny/np.maximum(.05, nz)
    inv = 1 / np.sqrt(1 + nx*nx + ny*ny)
    X, Y, Z = [(axis + e*nx + n*ny)*inv for axis, e, n in zip((x,y,z), east, north)]
    if detail:
        # Approximate the app's camera-mounted key and ambient diffuse light.
        # Specular, atmosphere and WebGL sampling remain viewer-only here.
        cosine = np.maximum(0, (1.8*X + 1.8*Y + 2.5*Z) / np.sqrt(12.73))
        linear = np.where(albedo <= .04045, albedo/12.92, ((albedo+.055)/1.055)**2.4)
        light = .95 + .65 * cosine[..., None] * np.array([1., .939, .855], np.float32)
        color = linear**.80 * light / np.pi
        srgb = np.where(color <= .0031308, color*12.92, 1.055*color**(1/2.4)-.055)
        return Image.fromarray(np.rint(np.clip(srgb, 0, 1)*255).astype(np.uint8))
    light = np.clip(-.43*X + .42*Y + .80*Z, 0, 1)
    gloss = np.clip(-.227*X + .221*Y + .948*Z, 0, 1)**80 * (1-rough)**6
    rgb = albedo**.91 * (.53 + .53 * light[..., None])
    rgb += .28 * gloss[..., None]
    blue = np.array([.22, .55, .91], np.float32)
    rgb += (1-z[..., None])**3 * blue * .67
    space = np.array([5,12,22], np.float32)/255
    sky = space + blue * .26 * np.exp(-np.maximum(r-1, 0)*61)[..., None]
    rgb = np.where((r < 1)[...,None], rgb, sky)
    return Image.fromarray((np.clip(rgb, 0, 1)*255).astype(np.uint8))


def proof():
    im = Image.new("RGB", (2400, 1610), "#050c16")
    draw = ImageDraw.Draw(im)
    def font(px, bold=False):
        for name in (("segoeuisb.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf","DejaVuSans.ttf")):
            try:
                return ImageFont.truetype(name, px)
            except OSError:
                continue
        return ImageFont.load_default(size=px)
    draw.text((64, 32), "PaleoEarth   /   Modern Earth", fill="#edf6fa", font=font(46, True))
    draw.text((2330, 47), "0 Ma     •     High quality     •     Orthographic views", anchor="ra",
              fill="#a2bccf", font=font(28))
    draw.line((66, 122, 2334, 122), fill="#263747", width=2)
    for row, (folder, label) in enumerate(((HERE.parent, "ORIGINAL"), (OUTPUT, "PROTOTYPE"))):
        maps = high_maps(folder, 1, original=row == 0)
        scale = normal_scales()["new" if row else "current"]
        y = 172 + 710*row
        draw.text((67, y + 297), label, font=font(26, True), fill="#9ae2d4" if row else "#afc0cf")
        for col, (title, lat, lon) in enumerate((("Africa",8,19), ("North Atlantic",50,-45), ("Antarctica",-80,35))):
            x = 259 + 694*col
            im.paste(orthographic(maps, lat, lon, 1000, scale).resize((633,633), Image.Resampling.LANCZOS), (x,y))
            if row == 0:
                draw.text((x+316, y-28), title, font=font(29), anchor="ma", fill="#dbe7ee")
    draw.text((66, 1550), "Scotese & Wright PaleoDEM    /    NASA Blue Marble and GEBCO    /    NOAA OISST and GPCP", font=font(22), fill="#90a5ba")
    im.save(OUTPUT / "comparison.jpg", quality=96, subsampling=0)


if __name__ == "__main__":
    proof()
    viewer()
