"""Two illustrative ground-ash treatments over the offline 252 Ma basalt bake."""
import json

import cv2
import numpy as np

import basalt
import generate
import plate_model as pm
from earth import saturate, smooth
from materials import mix, noise_source
from reference_data import digest
from study_siberia import OUTPUT, PLATE, WIDTH, background, local_coordinates

ROCK = OUTPUT / "252Ma"
ASH = OUTPUT / "ash"
BOUNDS = np.s_[250:1350, 4200:6600]
CHANNELS = ("diffuse", "roughness")
# Illustrative pulses on the same local plane as the flows. Each row gives
# east, south, clockwise angle from east, downwind length, width (km), weight.
# The lobes are art controls. None identifies a measured vent or ash thickness.
PULSES = {
    "regional": [
        (-535, -112, -21, 790, 131, .77),
        (-431,  315,  17, 830, 134, .85),
        (-212,  114, -36, 645, 130, .67),
        ( 111, -103,   4, 990, 152, .87),
        ( 267, -316, -23, 745, 119, .76),
        ( 381, -186,  27, 772, 126, .68),
    ],
    "wide": [
        (-440,  265,   8, 1940, 249, .54),
        (-126,   -7, -21, 1880, 227, .46),
        ( 275, -188,   5, 1840, 219, .57),
    ],
}
# Present-day lon, lat of samples E and C from Black et al. (2015), table 2.
SITES = {"Kotuy": (102.616, 71.203), "Angara": (102.723, 58.738)}
THRESHOLD = .10


def field(x, y, relief, slope, available, seed):
    """Share local fallout, grain and lighting across both 252 Ma options."""
    tile = noise_source(seed)

    def noise(a, b, offset):
        return cv2.remap(tile, x / a + offset, y / b + offset * 2,
                         cv2.INTER_CUBIC, borderMode=cv2.BORDER_WRAP)

    banks = noise(132, 83, 310)
    patches = noise(52, 33, 182)
    grit = noise(15, 13, 61)
    grain = noise(6, 6, 105)
    east = x + 36 * noise(165, 121, 370) + 10 * patches
    south = y + 36 * noise(217, 134, 220) + 12 * noise(65, 51, 120) + 4 * grit
    # Prefer low local relief and sheltered hollows. Break up windward ridges.
    retention = (1 - .52 * smooth(3, 21, slope)) * (1 - .53 * smooth(12, 210, relief))
    uneven = .26 * banks + .23 * patches + .17 * grit + .12 * grain + .22 * noise(118, 19, 255)
    retention *= .16 + .84 * smooth(-.70, .31, uneven - .0015 * relief)

    def spread(pulses):
        total = np.zeros_like(x)
        for cx, cy, angle, length, width, opacity in pulses:
            ca, sa = np.array([np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))], 'f')
            along = (east-cx)*ca + (south-cy)*sa
            across = (south-cy)*ca - (east-cx)*sa
            # Rapid upwind decay and a spreading, thinning downwind fan.
            f = saturate(along / length)
            distance = np.hypot(np.minimum(along, 0) / (1.37*width),
                                across / (width * (1.36 + 1.48*f)))
            deposit = opacity * (1 - smooth(0, 1, distance)) * (1 - smooth(0, 1, f))
            total += (1 - total) * deposit
        return total

    local = spread(PULSES["regional"])
    extra = spread(PULSES["wide"])
    # Avoid a very low opacity wash on the entire landscape.
    def weight(amount):
        return available * retention * smooth(.012, .075, amount) * amount

    tone = saturate(.55 + .12 * patches + .17 * grit + .15 * grain)
    common = dict(rgb=mix((111, 106, 101), (182, 174, 160), tone) / 255,
                  roughness=saturate(.91 + .026 * grit + .025 * grain))
    return dict(regional=dict(coverage=weight(local), **common),
                wide=dict(coverage=weight(local + (1 - local)*extra), **common))


def crop(name):
    """Place a cropped basalt layer on the larger ash grid."""
    view = json.loads((ROCK / "study.json").read_text())["view"]
    x, y = view["origin"]
    rows, cols = BOUNDS
    patch = cv2.imread(str(ROCK / f"{name}.png"), cv2.IMREAD_GRAYSCALE)
    grid = np.zeros((rows.stop-rows.start, cols.stop-cols.start), np.uint8)
    i, j = y-rows.start, x-cols.start
    grid[i:i+patch.shape[0], j:j+patch.shape[1]] = patch
    return grid


def ground(land, lake, ice, snow, basalt_weight):
    return ((land == 255) & (lake == 0) & (ice == 0)) * (1 - snow/np.float32(255)) * (
        1 - basalt_weight/np.float32(255))


def materials(base, seed):
    def mask(name):
        img = cv2.imread(str(base / f"masks/{name}.png"), cv2.IMREAD_GRAYSCALE)
        if img is None or img.shape != (WIDTH//2, WIDTH):
            raise ValueError(f"Check 252 Ma {name} mask")
        return img[BOUNDS].copy()

    available = ground(mask("land"), mask("lake"), mask("ice"), mask("snow"), crop("coverage"))
    yy, xx = np.mgrid[BOUNDS]
    x, y, (lon, lat) = local_coordinates(xx, yy, np.eye(3))
    with np.load(base / "geography.npz") as grid:
        bed = grid["elevation"]
    z = cv2.remap(bed, ((lon+180)*bed.shape[1]/360-.5).astype('f'),
                  ((90-lat)*bed.shape[0]/180-.5).astype('f'), cv2.INTER_LINEAR)
    dy = 2*np.pi*6371/WIDTH
    dx = dy*np.cos(np.deg2rad(lat.astype('f')))
    relief = z - cv2.GaussianBlur(z, (0, 0), 40/dx.mean(), sigmaY=40/dy)
    dzdy, dzdx = np.gradient(z)
    slope = np.hypot(dzdx/dx, dzdy/dy)
    return field(x, y, relief, slope, available, seed)


def edge_vectors(inside):
    edge = inside.astype(np.uint8)
    yy, xx = np.where(edge != cv2.erode(edge, np.ones((3, 3), np.uint8)))
    return pm.xyz(np.column_stack([(xx+BOUNDS[1].start+.5)*360/WIDTH-180,
                                   90-(yy+BOUNDS[0].start+.5)*360/WIDTH]))


def reach_km(weight, rock):
    """Furthest outer edge at a fixed blend weight, relative to the rock outline."""
    boundary = edge_vectors(rock)
    outer = edge_vectors((weight >= THRESHOLD) | rock)
    # Chunk the great-circle nearest-neighbour calculation.
    smallest = min(np.max(np.einsum("ik,jk->ij", outer[i:i+512], boundary), axis=1).min()
                   for i in range(0, len(outer), 512))
    return round(6371 * np.arccos(np.clip(smallest, -1, 1)))


def build():
    base, meta, index = background(252)
    record = json.loads((ROCK / "study.json").read_text())
    model = pm.Model.installed()
    if (record["ma"] != 252 or record["index"] != index or record["plate"] != PLATE
            or record["view"]["gridWidth"] != WIDTH or record["model_sha256"] != model.provenance()["model_sha256"]
            or record["terrain_sha256"] != digest(base / "geography.npz")):
        raise ValueError("Rebuild the 252 Ma basalt study")
    rotation = model.stage(0, 252, PLATE)
    sites = pm.lonlat(pm.xyz(np.array(list(SITES.values()))) @ rotation.T)
    settings = meta["settings"]
    inputs = {key: digest(ROCK / f"masters/{key}.png") for key in CHANNELS}
    seed = settings["seed"] + 252
    layers = materials(base, seed)
    rock = crop("outline") >= 128
    for name, material in layers.items():
        out = ASH / name
        weight = material["coverage"]
        if (weight[[0, -1]].any() or weight[:, [0, -1]].any() or not (weight > THRESHOLD).any()):
            raise ValueError(f"Check the {name} ash bounds")
        distance = reach_km(weight, rock)
        print(f"{name} / {distance} km from outline at {THRESHOLD:.0%} blend", flush=True)
        path = out / "study.json"
        path.unlink(missing_ok=True)
        generate.png(out / "weight.png", generate.encode(weight, 255))
        for key in CHANNELS:
            pixels = generate.read_master(ROCK, key, WIDTH)
            basalt.composite(pixels[BOUNDS], key, material, None, None)
            generate.png(out / f"masters/{key}.png", pixels)
            del pixels
        generate.export(out, settings, index, channels=CHANNELS)
        hashes = {p.relative_to(out).as_posix():digest(p) for p in (out/"textures").rglob("*.jpg")}
        info = dict(ma=252, index=index, variant=name, seed=seed, sites=dict(zip(SITES, sites.tolist())),
                    pulses=PULSES["regional"] + (PULSES["wide"] if name=="wide" else []),
                    rock_sha256=digest(ROCK/"study.json"), input_masters=inputs,
                    origin=[BOUNDS[1].start, BOUNDS[0].start], gridWidth=WIDTH,
                    threshold=THRESHOLD, reach_km=distance, output_sha256=hashes)
        path.write_text(json.dumps(info, indent=2)+"\n")


if __name__ == "__main__":
    build()
