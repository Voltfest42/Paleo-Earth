"""Modern benchmark and shared PaleoEarth texture export pipeline."""
import argparse
import json
import time

import cv2
import numpy as np
from PIL import Image

import earth
import paratethys
import yucatan
from materials import MASKS, noise_source, surface
from reference_data import HERE, WORK, verify

MASTER_WIDTH = 8192
EDITS = HERE / "overrides/0Ma"
CHANNELS = ("diffuse", "normal", "roughness")
# Diffuse and tangent normals share a texel grid. Roughness is smoother.
TIERS = {"high": (4096, 4096, 2048), "medium": (2048, 2048, 1024), "low": (1024, 1024, 1024)}


def read_settings():
    settings = json.loads((HERE / "settings.json").read_text())
    for key, lo, hi in (("satellite_weight", 0, 1), ("detail", 0, 3), ("shelf", 0, 1),
                        ("normal_strength", 0, 100), ("jpeg_quality", 1, 100), ("seed", 0, 2**32-1)):
        if not lo <= settings[key] <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
    return settings


def read_overrides(directory, width, *, extra=()):
    """Allow full grayscale masks or sparse straight-alpha brush strokes."""
    directory.mkdir(exist_ok=True, parents=True)
    edits = {}
    for path in directory.glob("*.png"):
        name = path.stem
        if name not in (*MASKS[1:], *CHANNELS, "deep_ocean", *extra):
            raise ValueError(f"Unknown or protected mask {path.name}")
        arr = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if arr is None or arr.shape[:2] != (MASTER_WIDTH // 2, MASTER_WIDTH):
            raise ValueError(f"{path.name} must be {MASTER_WIDTH} x {MASTER_WIDTH // 2}")
        if name in ("diffuse", "normal"):
            if arr.ndim != 3 or arr.shape[2] != 4:
                raise ValueError(f"Use an RGBA PNG for {name} brush strokes")
            arr = cv2.cvtColor(arr, cv2.COLOR_BGRA2RGBA)
        elif arr.ndim == 3:
            arr = np.ascontiguousarray(arr[..., [2, 3]] if arr.shape[2] == 4 else arr[..., 2])
        if name == "deep_ocean":
            arr = ocean_selection(arr)
        if width != MASTER_WIDTH:
            arr = downsample_edit(arr, width)
        edits[name] = arr
    return edits


def ocean_selection(arr):
    """Threshold red times opacity. Keep geography binary at master resolution."""
    weight = normalized(arr)
    if weight.ndim == 3:
        weight = weight[..., 0] * weight[..., 1]
    return (weight >= .5).astype(np.uint8) * 255


def expected_land(source, edits, age=None):
    source = paratethys.correct_reference(source, age)
    source = yucatan.correct_reference(source, age)
    if "deep_ocean" not in edits:
        return source
    return np.where(edits["deep_ocean"] >= 128, 0, source).astype(np.uint8)


def normalized(arr):
    return arr.astype(np.float32) / np.iinfo(arr.dtype).max


def downsample_edit(arr, width):
    if arr.ndim == 2:
        return earth.resize(arr, width, cv2.INTER_AREA)
    # Premultiply only for filtering, so fully transparent RGB cannot bleed.
    alpha = normalized(arr[..., -1])
    coverage = earth.resize(alpha, width, cv2.INTER_AREA)
    small = np.empty((width // 2, width, arr.shape[2]), arr.dtype)
    for i in range(arr.shape[2] - 1):
        mean = earth.resize(normalized(arr[..., i]) * alpha, width, cv2.INTER_AREA)
        small[..., i] = encode(mean / np.maximum(coverage, 1e-8), np.iinfo(arr.dtype).max)
    small[..., -1] = encode(coverage, np.iinfo(arr.dtype).max)
    return small


def paint(original, patch, normal=False):
    if patch.ndim == 2:
        return patch
    alpha = patch[..., -1:]
    value = patch[..., :-1]
    if original.ndim == 2:
        return original + (value[..., 0] - original) * alpha[..., 0]
    if not normal:
        return original + (value - original) * alpha
    mixed = original + (value * 2 - 1 - original) * alpha
    length = np.linalg.norm(mixed, axis=2, keepdims=True)
    return np.where((alpha > 0) & (length > 1e-5), mixed / np.maximum(length, 1e-5), original)


def png(path, arr):
    """Write a single finished image atomically. Arrays use RGB throughout."""
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp.png")
    pixels = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR) if arr.ndim == 3 else arr
    if not cv2.imwrite(str(tmp), pixels, [cv2.IMWRITE_PNG_COMPRESSION, 3]):
        raise OSError(f"Cannot write {path}")
    tmp.replace(path)


def encode(value, maxval=65535):
    return np.rint(earth.saturate(value) * maxval).astype(np.uint16 if maxval == 65535 else np.uint8)


def prepare(width, settings):
    print("Reading sea ice, precipitation and temperature", flush=True)
    inputs = {"climate": earth.climate(), "noise": noise_source(settings["seed"])}
    print("Estimating annual snow and land color from 12 months", flush=True)
    inputs["land_color"], inputs["snow"], inputs["glacier"], inputs["lake"] = earth.annual_land(width)
    print("Sampling terrain and summer contrast", flush=True)
    inputs["height"] = earth.relief(width)
    inputs["detail"] = earth.fine_detail(width)
    inputs["dem"] = earth.load_dem(width)
    return inputs


def bake(directory, width, settings, edits, *, frame=1, provider=prepare, extra_masks=(), finish=None):
    inputs = provider(width, settings)
    age = inputs.get("age")
    shape = (width // 2, width)
    masks = {name: np.empty(shape, np.uint8) for name in (*MASKS, *extra_masks)}
    diffuse = np.empty((*shape, 3), np.uint16)
    normals = np.empty_like(diffuse)
    roughness = np.empty(shape, np.uint16)
    print(f"Synthesizing {width} x {width // 2}", flush=True)
    for start in range(0, width // 2, 128):
        end = min(start + 128, width // 2)
        band = slice(start, end)
        patches = {name: normalized(arr[band]) for name, arr in edits.items()}
        active, albedo, n, rough = surface(inputs, settings, start, end, patches)
        for key, val in active.items():
            masks[key][band] = encode(val, 255)
        if "diffuse" in patches:
            albedo = paint(albedo, patches["diffuse"])
        if "roughness" in patches:
            rough = paint(rough, patches["roughness"])
        if "normal" in patches:
            n = paint(n, patches["normal"], normal=True)
        diffuse[band] = encode(albedo)
        normals[band] = encode(n * .5 + .5)
        roughness[band] = encode(rough)
    if finish:
        finish(age, inputs["dem"], settings, dict(diffuse=diffuse, normal=normals, roughness=roughness))
    del inputs
    reference = WORK / f"blender_edits/sealevel/earth_sealevel_mask_8k_{frame}.png"
    if frame is not None and width == MASTER_WIDTH and reference.is_file():
        source = cv2.imread(str(reference), cv2.IMREAD_GRAYSCALE)
        if not np.array_equal(masks["land"], expected_land(source, edits, age)):
            raise ValueError("Coastline differs from the 8K reference plus ocean edits")
        print("Verified project coastline including ocean edits", flush=True)
    print("Saving 16-bit masters and 8-bit masks", flush=True)
    for key, arr in masks.items():
        png(directory / "masks" / (key + ".png"), arr)
    for key, arr in zip(CHANNELS, (diffuse, normals, roughness)):
        png(directory / "masters" / (key + ".png"), arr)


def read_master(directory, key, width):
    path = directory / "masters" / (key + ".png")
    im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    shape = (width // 2, width) + (() if key == "roughness" else (3,))
    if im is None or im.shape != shape or im.dtype != np.uint16:
        raise ValueError(f"Expected a 16-bit PNG with shape {shape} at {path}")
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB) if im.ndim == 3 else im


def reduce_map(im, key, width):
    """Area filter albedo in linear light and renormalize tangent normals."""
    factor = im.shape[1] // width
    if im.shape[1] != width * factor or factor < 1:
        raise ValueError("Expected integer downsampling")
    out = np.empty((width // 2, width) + im.shape[2:], np.uint8)
    for y in range(0, width // 2, 64):
        stripe = im[y*factor:(y+64)*factor].astype(np.float32) / 65535
        if key == "diffuse":
            stripe = np.where(stripe <= .04045, stripe / 12.92, ((stripe + .055) / 1.055) ** 2.4)
        small = cv2.resize(stripe, (width, stripe.shape[0] // factor), interpolation=cv2.INTER_AREA)
        if key == "diffuse":
            small = np.where(small <= .0031308, small * 12.92, 1.055 * small ** (1/2.4) - .055)
        elif key == "normal":
            vector = small * 2 - 1
            length = np.linalg.norm(vector, axis=2, keepdims=True)
            small = vector / np.maximum(length, 1e-8) * .5 + .5
        out[y:y+64] = encode(small, 255)
    return out


def export(directory, settings, frame=1, *, channels=CHANNELS, texture_root=None,
           master_width=MASTER_WIDTH):
    print("Building application quality tiers", flush=True)
    if texture_root is None:
        texture_root = directory / "textures"
    for idx, key in enumerate(CHANNELS):
        if key not in channels:
            continue
        master = read_master(directory, key, master_width)
        for tier, widths in TIERS.items():
            if max(widths) > master_width:
                continue
            width = widths[idx]
            target = texture_root / tier / f"earth_{key}_{width // 1024}k_{frame}.jpg"
            target.parent.mkdir(exist_ok=True, parents=True)
            small = reduce_map(master, key, width)
            tmp = target.with_suffix(".tmp.jpg")
            Image.fromarray(small).save(tmp, quality=settings["jpeg_quality"], subsampling=0, optimize=True)
            tmp.replace(target)
        del master


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--draft", action="store_true", help="Render separate 2K proofs only")
    mode.add_argument("--export-only", action="store_true", help="Re-export existing 16-bit masters")
    args = parser.parse_args()
    settings = read_settings()
    width = 2048 if args.draft else MASTER_WIDTH
    directory = HERE / "output" / ("draft" if args.draft else "0Ma")
    t0 = time.perf_counter()
    if not args.export_only:
        verify()
        edits = read_overrides(EDITS, width)
        print("Overrides:", ", ".join(sorted(edits)) or "none", flush=True)
        bake(directory, width, settings, edits)
        record = {"age_ma": 0, "frame": 1, "width": width, "settings": settings,
                  "overrides": sorted(edits), "reference": "sources.sha256"}
        (directory / "bake.json").write_text(json.dumps(record, indent=2) + "\n")
    if not args.draft:
        export(directory, settings)
        import review
        review.proof()
        review.viewer()
    print(f"Finished in {time.perf_counter()-t0:.1f} s at {directory}")


if __name__ == "__main__":
    main()
