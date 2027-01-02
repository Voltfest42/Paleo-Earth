"""Bake an irregular age offline, or install a verified, scheduled GPlates bake locally."""
import argparse
import json

import cv2
import numpy as np
from PIL import Image

import build_event
import climate_maps
import earth
from frames import FRAMES, frame_key, parse_age
import generate
import kpg
import messinian
import paleoland
from plate_model import BORDERS, OUTPUT, Model, political_lines
from reconstruct import NATIVE, Reconstruction, area_fraction, bracket, terrain, warp
from reference_data import HERE, digest
import topography
import yucatan
from texture_layout import continent_files, frame_files, install, texture_layout

ROOT = HERE.parent
WIDTH = generate.MASTER_WIDTH


def name(age):
    return f"{int(age) if int(age) == age else age}Ma"


def source_ids(age):
    path, _ = next(continent_files(frame_key(age)))
    return ROOT / path


def candidate_path(directory, site_path, index=None):
    """Keep earlier private bakes and their recorded checksums usable in place."""
    # Private bakes use their source ID, deep_time and ungrouped borders.
    if index is not None:
        stem, ext = site_path.rsplit(".", 1)
        site_path = f"{stem.rsplit('_', 1)[0]}_{index}.{ext}".replace("/recent/", "/deep_time/")
    site_path = site_path.replace("textures/borders/deep_time/", "textures/borders/")
    if (directory / "textures/surface/high").is_dir():
        if site_path.startswith("textures/continents_"):
            return site_path.replace("/deep_time/medium", "")
        return site_path.replace("/deep_time", "")
    return site_path


def glaciation(r):
    if not any(a in paleoland.SHEETS or a == 0 for a in r.ages):
        return None

    def ice(age):
        if age in paleoland.SHEETS:
            return paleoland.ice_margin(age)
        if age == 0:
            file = HERE / "output/timeline/0Ma/masks/ice.png"
            with Image.open(file) as img:
                return earth.resize(np.array(img, np.float32)/255, NATIVE, cv2.INTER_AREA)
        return np.zeros((NATIVE//2, NATIVE), np.float32)

    return r.interpolate(*map(ice, r.ages))


def continent_ids(r, land):
    # Choose the closer anchor's categorical palette. Do not mix RGB IDs
    # or import the more distant anchor's potentially different continent names.
    side = int(r.fraction >= .5)
    source = source_ids(r.ages[side])
    colors = cv2.imread(str(source))
    if colors is None or colors.shape != (1024, 2048, 3):
        raise ValueError(f"Bad continent IDs at {source}")
    moved = warp(colors, r.offsets[side], categorical=True)
    mask = earth.resize(land, 2048, cv2.INTER_AREA) >= 128
    moved[~mask] = 0
    if not moved.any():
        raise ValueError("No matching continent IDs")
    ids = build_event.extend_ids(moved, land)
    if not np.array_equal(ids[..., :3].any(axis=2), mask):
        raise ValueError("Continent IDs disagree with reconstructed shoreline")
    return ids


def save_layers(r, directory, index, land, parts):
    lines = political_lines(parts, WIDTH)
    for tier, (width, _, _) in generate.TIERS.items():
        path = directory / f"textures/borders/{tier}/earth_borders_{width//1024}k_{index}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        pixels = earth.resize(lines, width, cv2.INTER_AREA)
        if not cv2.imwrite(str(path), cv2.cvtColor(pixels, cv2.COLOR_GRAY2BGRA)):
            raise OSError(path)
    path, outline = (directory / candidate_path(directory, name) for name, _ in continent_files(index))
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), continent_ids(r, land)):
        raise OSError(path)
    if not build_event.generate_outlines(path, outline):
        raise OSError(outline)


def save_maps(age, directory, index, settings, dem, land, fields, water_level=None):
    quality = settings["jpeg_quality"]
    relief = topography.tint(dem, generate.TIERS["high"][0], water_level=water_level)
    for tier, (width, _, _) in generate.TIERS.items():
        topography.save_diffuse(directory / candidate_path(directory, "textures/topography/deep_time"),
                                tier, age, earth.resize(relief, width, cv2.INTER_AREA),
                                quality, index=index)
        coverage, edge = climate_maps.coastline(land, width)
        for mode, field in fields.items():
            rgb = climate_maps.render(field, False, climate_maps.PALETTES[mode]["stops"], coverage, edge)
            root = directory / candidate_path(directory, f"textures/{mode}/deep_time")
            topography.save_diffuse(root, tier, age, rgb, quality, index=index)


def verify(directory, index):
    layout = {candidate_path(directory, path): spec
              for path, spec in frame_files(index)}
    names = {path.relative_to(directory).as_posix() for path in (directory / "textures").rglob("*")
             if path.is_file()}
    if names != layout.keys():
        raise ValueError(f"Missing or unexpected textures: {names ^ layout.keys()}")
    for path, (fmt, mode, width) in layout.items():
        with Image.open(directory / path) as image:
            if (image.format, image.mode, image.size) != (fmt, mode, (width, width//2)):
                raise ValueError(f"Unexpected image at {path}")
            image.load()
            if all(low == high for low, high in image.convert("RGB").getextrema()):
                raise ValueError(f"Empty texture at {path}")
    return {path: digest(directory / path) for path in sorted(names)}


def verify_masters(directory, land):
    for channel in generate.CHANNELS:
        image = generate.read_master(directory, channel, WIDTH)
        if image.min() == image.max():
            raise ValueError(f"Empty {channel} master")
        if channel == "normal":
            vectors = image[::5, ::5].astype(np.float32)/32767.5 - 1
            if np.max(np.abs(np.linalg.norm(vectors, axis=2) - 1)) > 3e-5:
                raise ValueError("Invalid normal vectors")
        del image
    for name in generate.MASKS:
        mask = cv2.imread(str(directory / f"masks/{name}.png"), cv2.IMREAD_UNCHANGED)
        if mask is None or mask.shape != land.shape or mask.dtype != np.uint8:
            raise ValueError(f"Invalid {name} mask")
        if name == "land" and not np.array_equal(land, mask):
            raise ValueError("Reconstructed and rendered coastlines disagree")
        if name == "sea_ice" and np.any(mask & land):
            raise ValueError("Sea ice on land")


def candidate_index(age, index=None):
    """A scheduled reconstruction owns its ID, including during offline rebuilds."""
    row = FRAMES.get(age)
    if row:
        if row["source"] != "gplates" or index not in (None, row["index"]):
            raise ValueError(f"Candidate conflicts with the scheduled frame at {age} Ma")
        return row["index"]
    taken = {f["index"] for f in FRAMES.values()}
    if index is None:
        record = OUTPUT / name(age) / "bake.json"
        if record.exists():
            index = json.loads(record.read_text())["index"]
        else:
            # Other offline candidates can have higher IDs than the active manifest.
            taken.update(json.loads(p.read_text())["index"] for p in OUTPUT.glob("*Ma/bake.json"))
            index = max(taken) + 1
    if type(index) is not int or index <= 0 or index in taken:
        raise ValueError("Choose an unused texture ID")
    return index


def scheduled_sources(age):
    """Return checked source paths and hashes keyed by runtime destination."""
    row = FRAMES.get(age)
    if not row or row["source"] != "gplates":
        raise ValueError("Only scheduled GPlates ages can be installed")
    directory = OUTPUT / name(age)
    record = json.loads((directory / "bake.json").read_text())
    scenario = messinian.STAGES.get(age)
    expected = "messinian" if scenario else "impact-winter" if age == 66 else None
    if (record["source"] != row["source"] or record["ma"] != age or record["index"] != row["index"]
            or tuple(record["anchors"]) != bracket(age) or record["sea_level_offset_m"] != 0
            or row.get("scenario") != expected or record.get("event") != scenario):
        raise ValueError(f"Unexpected reconstruction or scenario at {age} Ma")
    if 5 < age <= 6:
        # A previous bake at the same ID may predate the Caspian correction.
        with np.load(directory / "geography.npz") as grids:
            bed = grids["elevation"]
            region = bed[round(42*NATIVE/360):round(53*NATIVE/360),
                         round(227*NATIVE/360):round(234*NATIVE/360)]
            if (region <= 0).mean() < .4:
                raise ValueError(f"Missing Caspian basin at {age} Ma. Rebuild the candidate.")
    if age in yucatan.RECONSTRUCTED and record.get("yucatan_shelf") != 1:
        raise ValueError(f"Rebuild {age} Ma with the Yucatán shelf correction")
    if age in (66, 67) and not kpg.sources(age).items() <= record["input_sha256"].items():
        raise ValueError(f"Rebuild {age} Ma with the current K–Pg inputs")
    hashes = verify(directory, row["index"])
    if hashes != record["output_sha256"]:
        raise ValueError(f"Candidate textures changed after baking at {age} Ma")
    sources = {}
    for path in texture_layout([row]):
        source = candidate_path(directory, path, row["index"])
        sources[path] = directory / source, hashes[source]
    return sources


def install_scheduled(age):
    """Only copy reviewed runtime assets. Preserve the original bake and its layout."""
    if age in (251, 252):
        raise ValueError("Use install_siberia.py to include the reviewed volcanic surface")
    sources = scheduled_sources(age)
    changed = 0
    for path, (source, expected) in sources.items():
        changed += install(source, ROOT / path)
        if digest(ROOT / path) != expected:
            raise ValueError(f"Installed file differs from bake: {path}")
    print(f"{age} Ma: verified {len(sources)} textures, installed {changed} locally")


def preserve_shelves(z, left, right, fraction):
    """Keep flat water at the 5 Ma datum until the interpolated shore reaches it."""
    # A zero-height shelf blended with ANY positive height immediately dries.
    # On these cells use distances to the two transported coasts instead.
    # Pad the date line to avoid treating the map edge as a shoreline.
    def distance(mask):
        extended = cv2.copyMakeBorder(mask.astype(np.uint8), 0, 0, 180, 180, cv2.BORDER_WRAP)
        return cv2.distanceTransform(extended, cv2.DIST_L2, 5)[:, 180:-180] - .5

    flat = (left == 0) & (right > 0)
    remaining = distance(left <= 0) * (1-fraction) > distance(right > 0) * fraction
    # Keep the reviewed Mediterranean relief and its narrow divides intact.
    scale = z.shape[1]/360
    flat[round(43*scale):round(61*scale), round(172*scale):round(218*scale)] = False
    z[flat & remaining] = 0


def build(age, sea_level=0., *, index=None, background_only=False):
    if not 0 < age < 540 or not np.isfinite(sea_level):
        raise ValueError("Use an intermediate age and a finite sea-level offset")
    if int(age) == age:
        age = int(age)
    lowstand = None if background_only else messinian.STAGES.get(age)
    events = not background_only and age in (66, 67)
    if lowstand and sea_level != 0:
        raise ValueError("The Messinian lowstand uses a fixed ocean datum. Use --background-only for other offsets.")
    directory = (OUTPUT / "background" if background_only else OUTPUT) / name(age)
    record = directory / "bake.json"
    index = candidate_index(age, index)
    model = Model.installed()
    surface = directory / candidate_path(directory, "textures/surface/deep_time")
    if any((surface / "high").glob("*.jpg")) and not (
            surface / f"high/earth_diffuse_4k_{index}.jpg").exists():
        raise ValueError("This candidate folder already uses a different texture ID")
    cv2.setNumThreads(3)
    print(f"Reconstructing {age} Ma with GPlates", flush=True)
    r = Reconstruction.at(model, age)
    a, b = map(terrain, r.ages)
    r = r.fit(a, b)
    left, right = warp(a, r.offsets[0]), warp(b, r.offsets[1])
    z = r.mix(left, right)
    # Keep the source terrain unmodified during fitting. Otherwise the younger
    # flooded basin would also be transported into the pre-impact platform.
    yucatan.restore(z, age)
    if events and age == 66:
        kpg.flooded_crater(z)
    z -= np.float32(sea_level)
    if 5 < age <= 6 and not sea_level:
        preserve_shelves(z, left, right, r.fraction)
    extra = {}
    if lowstand:
        messinian.close_gateway(z)
        extra["water_level"] = messinian.water_level(z, lowstand)
    fields = r.fields()
    if events and age == 66:
        background = fields["temperature"]
        fields["temperature"] = kpg.winter(r)
    margin = glaciation(r)
    parts = model.reconstruct(age, BORDERS)
    directory.mkdir(parents=True, exist_ok=True)
    # A missing completion record indicates a partial render.
    record.unlink(missing_ok=True)
    np.savez_compressed(directory / "geography.npz", elevation=z, **fields, **extra,
                        plate_id=r.ids, overlap=r.overlap, disagreement=(left > 0) != (right > 0))
    stats = r.coverage(z > extra.get("water_level", 0))
    stats["anchor_land_water_disagreement"] = area_fraction((left > 0) != (right > 0))
    stats["unassigned_border_parts_skipped"] = sum(pid is None for pid, _ in parts)
    print(f"Sources {r.ages}, coverage {stats}", flush=True)
    del a, b, left, right
    dem = earth.resize(z, WIDTH)
    topography.repair(dem, age)
    # Re-evaluate connectivity after resampling. Interpolating a discontinuous
    # water level would create phantom shorelines beside the old coast.
    level = messinian.water_level(dem, lowstand) if lowstand else None
    land = (dem > (level if lowstand else 0)).astype(np.uint8)*255
    if lowstand:
        stats["exposed_basin_fraction"] = area_fraction(land > 0, level < 0)
        print(f"Messinian lowstand exposes {stats['exposed_basin_fraction']:.1%} of the basin", flush=True)
    settings = generate.read_settings()
    brush = HERE / "overrides" / name(age)
    edits = generate.read_overrides(brush, WIDTH)

    def inputs(width, options):
        prepared = paleoland.prepare_fields(age, width, options, dem, fields["temperature"],
                                            fields["rainfall"], margin, nodes=False)
        if events and age == 66:
            prepared["background_temperature"] = background
        return messinian.prepare_surface(prepared, level) if lowstand else prepared

    generate.bake(directory, WIDTH, settings, edits, frame=index, provider=inputs,
                  finish=kpg.decorate if events else None)
    verify_masters(directory, land)
    generate.export(directory, settings, index, texture_root=surface)
    save_maps(age, directory, index, settings, dem, land, fields, level)
    save_layers(r, directory, index, land, parts)
    hashes = verify(directory, index)
    sources = {}
    if events:
        sources.update(kpg.sources(age))
    for anchor in r.ages:
        sources.update(paleoland.provenance(anchor))
        if anchor == 0:
            for path in (HERE / "output/timeline/0Ma/masks/ice.png", paleoland.SOURCES / earth.RAIN):
                sources[str(path.relative_to(ROOT).as_posix())] = digest(path)
        for path in (HERE / f"topography_edits/{anchor}Ma.npz", HERE / f"overrides/{anchor}Ma/deep_ocean.png"):
            if path.exists():
                sources[path.relative_to(ROOT).as_posix()] = digest(path)
    ids = source_ids(r.ages[int(r.fraction >= .5)])
    sources[ids.relative_to(ROOT).as_posix()] = digest(ids)
    for path in brush.glob("*.png"):
        sources[path.relative_to(ROOT).as_posix()] = digest(path)
    metadata = dict(ma=age, index=index, source="gplates", anchors=r.ages, fraction=r.fraction,
                    sea_level_offset_m=sea_level, settings=settings, coverage=stats,
                    **model.provenance(), input_sha256=sources, output_sha256=hashes)
    if age in yucatan.RECONSTRUCTED:
        metadata["yucatan_shelf"] = 1
    if lowstand:
        metadata["event"] = lowstand
    record.write_text(json.dumps(metadata, indent=2)+"\n")
    print(f"Verified {len(hashes)} candidate textures at {directory / 'textures'}", flush=True)
    return directory


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--age", type=parse_age, required=True)
    parser.add_argument("--index", type=int, help="Defaults to the scheduled, existing or next free ID")
    parser.add_argument("--install", action="store_true", help="Verify and install an existing scheduled bake without rebuilding")
    parser.add_argument("--background-only", action="store_true",
                        help="Omit event modifiers and save separately under reconstructions/background")
    parser.add_argument("--sea-level", type=float, default=0,
                        help="Additional metres relative to interpolated seas. Positive raises sea level.")
    args = parser.parse_args()
    if args.install:
        if args.index is not None or args.background_only or args.sea_level != 0:
            parser.error("--install only takes --age")
        install_scheduled(args.age)
        raise SystemExit(0)
    directory = build(args.age, args.sea_level, index=args.index, background_only=args.background_only)
    import review_topography
    review_topography.build(directory / "review.html", candidate=directory)
