"""Bake a separate Siberian Traps surface study from existing 8K masters."""
import gzip
import json
from xml.etree import ElementTree

import cv2
import numpy as np

import basalt
import generate
import plate_model as pm
import regional_footprints
from frames import frame_id
from reference_data import HERE, digest

OUTPUT = HERE / "output/siberia"
WIDTH = generate.MASTER_WIDTH
PLATE = 401
FEATURE = "GPlates-0b97455c-83b4-4ec2-8eba-6881261d8117"
CENTER = (57.5, 44)
WEATHER = {252: 0., 251: .40, 250: .78}
# Illustrative sheets, oldest first. Each relative freshness is followed
# by lobes (east, south, semi-major, semi-minor in km, clockwise degrees)
# in the 252 Ma view. These are art directions, not mapped eruption sites.
SHEETS = (
    (.38, [(-294, 250, 258, 104, 7), (-372, 125, 179, 86, -27)]),
    (.52, [(161, -197, 264, 96, -51), (137, -278, 187, 56, -84)]),
    (.65, [(-96, 93, 220, 96, -26), (69, 29, 173, 64, 9)]),
    (.83, [(-360, 153, 170, 61, 31), (-260, 205, 166, 49, 16),
           (-430, 70, 116, 35, 56)]),
    (.94, [(-111, 63, 180, 51, -38), (11, -56, 144, 43, -30),
           (32, -130, 105, 33, -72)]),
    (.76, [(200, -140, 171, 53, -11), (302, -200, 125, 34, -42)]),
    (1., [(-399, 280, 129, 35, -8), (-308, 262, 94, 24, 12)]),
)


def source_polygon(path):
    """Use present-day geometry only. The source catalogue has a different clock."""
    with gzip.open(path) as stream:
        for _, feature in ElementTree.iterparse(stream):
            if not feature.tag.endswith("}LargeIgneousProvince"):
                continue
            if feature.findtext("{*}identity") == FEATURE:
                rings = feature.findall(".//{*}posList")
                if (feature.findtext("{*}name") != "SIBERIAN TRAPS, EXTRUSIVE VOLCANICS"
                        or len(rings) != 1):
                    raise ValueError("Check the Johansson v2 volcanic rock feature")
                points = np.fromstring(rings[0].text, sep=" ").reshape(-1, 2)[:, ::-1]
                if not np.allclose(points[0], points[-1]):
                    raise ValueError("Unclosed outline")
                return points
            feature.clear()
    raise ValueError(f"Missing volcanic rock geometry in {path}")


def background(age):
    group = "reconstructions" if age in (251, 252) else "timeline"
    directory = HERE / f"output/{group}/{age}Ma"
    meta = json.loads((directory / "bake.json").read_text())
    if group == "timeline":
        if meta["age_ma"] != age or meta["frame"] != frame_id(age):
            raise ValueError(f"Unexpected reference at {age} Ma")
        return directory, meta, meta["frame"]
    if meta["ma"] != age or meta["anchors"] != [250, 255] or meta["sea_level_offset_m"]:
        raise ValueError(f"Unexpected candidate at {age} Ma")
    return directory, meta, meta["index"]


def local_coordinates(xx, yy, to_reference):
    """Move pixel centres into one fixed metric projection attached to Siberia."""
    lon = (xx + .5) * 360 / WIDTH - 180
    lat = 90 - (yy + .5) * 360 / WIDTH
    vectors = pm.xyz(np.column_stack([lon.ravel(), lat.ravel()])) @ to_reference.T
    la, lo = np.deg2rad(CENTER)
    basis = np.array([[-np.sin(lo), np.cos(lo), 0],
                      [np.sin(la)*np.cos(lo), np.sin(la)*np.sin(lo), -np.cos(la)]])
    x, y = ((vectors @ basis.T) * 6371).T.reshape(2, *xx.shape)
    return x.astype('f'), y.astype('f'), pm.lonlat(vectors).T.reshape(2, *xx.shape)


def patch(polygon, rotation, to_reference, bed, weather, seed):
    ll = pm.lonlat(pm.xyz(polygon) @ rotation.T)
    ring, = pm.paths(ll, WIDTH, True)
    x0, y0, w, h = cv2.boundingRect(ring // 16)
    # Pad the signed distance field for the existing regional glow shader.
    x0, y0, w, h = x0 - 80, y0 - 80, w + 160, h + 160
    bounds = np.s_[y0:y0+h, x0:x0+w]
    mask = np.zeros((h, w), np.uint8)
    cv2.fillPoly(mask, [ring - np.int32([x0, y0])*16], 1, shift=4)
    yy, xx = np.mgrid[bounds]
    x, y, (lon, lat) = local_coordinates(xx, yy, to_reference)
    # Topography at the time of emplacement controls the pattern at all dates.
    z = cv2.remap(bed, ((lon+180)*bed.shape[1]/360-.5).astype('f'),
                  ((90-lat)*bed.shape[1]/360-.5).astype('f'), cv2.INTER_LINEAR)
    dy = 2*np.pi*6371/WIDTH
    dx = (dy*np.cos(np.deg2rad(90-(yy+.5)*360/WIDTH))).astype('f')
    ratio = float(dx.mean()/dy)
    relief = z - cv2.GaussianBlur(z, (0, 0), 55/(dy*ratio), sigmaY=55/dy)
    square = cv2.resize(mask, (w, round(h/ratio)), interpolation=cv2.INTER_NEAREST)
    inside = cv2.distanceTransform(square, cv2.DIST_L2, 5)
    edge = cv2.resize(inside, (w, h)) * dx * mask
    layers = basalt.field(x, y, relief, edge, SHEETS, seed, weather)
    return bounds, mask, layers, (dx, dy)


def bake(age, model, source, polygon, bed):
    base, meta, index = background(age)
    settings = meta["settings"]
    provenance = model.provenance()
    if age != 250 and meta["model_sha256"] != provenance["model_sha256"]:
        raise ValueError("Reconstruct the background with the current PALEOMAP model")
    bounds, mask, layers, spacing = patch(polygon, model.stage(0, age, PLATE),
                                         model.stage(age, 252, PLATE), bed,
                                         WEATHER[age], settings["seed"])
    out = OUTPUT / f"{age}Ma"
    land = cv2.imread(str(base / "masks/land.png"), cv2.IMREAD_GRAYSCALE)
    if land is None or land.shape != (WIDTH//2, WIDTH) or np.any((land[bounds] == 0) & (mask > 0)):
        raise ValueError(f"Check coastline under volcanic rocks at {age} Ma")
    record_path = out / "study.json"
    record_path.unlink(missing_ok=True)
    view = dict(origin=[bounds[1].start, bounds[0].start], gridWidth=WIDTH)
    regional_footprints.save(out / "outline.png", mask, tolerance=.85)
    for name in ("coverage", "fresh"):
        generate.png(out / f"{name}.png", generate.encode(layers[name], 255))
    print(f"{age} Ma / exposed weight {layers['coverage'].sum()/mask.sum():.1%}", flush=True)
    inputs = {}
    for key in generate.CHANNELS:
        path = base / f"masters/{key}.png"
        inputs[key] = digest(path)
        pixels = generate.read_master(base, key, WIDTH)
        basalt.composite(pixels[bounds], key, layers, spacing, settings["normal_strength"])
        generate.png(out / f"masters/{key}.png", pixels)
        del pixels
    generate.export(out, settings, index)
    hashes = {p.relative_to(out).as_posix():digest(p) for p in (out/"textures").rglob("*.jpg")}
    record = dict(ma=age, index=index, view=view, feature=FEATURE, source_sha256=digest(source),
                  plate=PLATE, weather=WEATHER[age], seed=settings["seed"], sheets=SHEETS,
                  input_masters=inputs, terrain_sha256=digest(background(252)[0]/"geography.npz"),
                  output_sha256=hashes, **provenance)
    record_path.write_text(json.dumps(record, indent=2)+"\n")


def build():
    model = pm.Model.installed()
    source = (model.exe.parent / "GeoData/FeatureCollections/IgneousProvinces/Johansson_2018"
              / "Johansson_etal_2018_VolcanicProvinces_v2.gpmlz")
    polygon = source_polygon(source)
    with np.load(background(252)[0] / "geography.npz") as grid:
        bed = grid["elevation"]
    for age in WEATHER:
        bake(age, model, source, polygon, bed)


if __name__ == "__main__":
    build()
