"""One impact winter and three stages of flood basalts. See RECONSTRUCTION.md."""
import gzip
from xml.etree import ElementTree

import cv2
import numpy as np

import basalt
import earth
from earth import smooth, saturate
from frames import frame_key
from materials import mix, noise_source
import plate_model as pm
from reference_data import HERE, TEMP, digest
import yucatan

WIDTH = 8192
WINTER = TEMP.parent / "065_temp.csv"
# View origins and widths on the global master grid. Height is half the width.
CROPS = {"chicxulub": (2256, 1360, 448), "deccan-traps": (5040, 2320, 896)}
# Leave the actual rim and suspended sediment visible inside the locator.
CHICXULUB_LOCATOR_KM = 2 * 95
# Plate 501, present centre 76 E, 21.5 N. Local east rotation in degrees.
INDIA = {67: (59.917875, -23.155129, -25.719378),
         66: (60.184746, -21.953729, -25.330085),
         65: (60.439330, -20.749261, -24.953855)}


def footprint_path(site, age):
    prefix = "crater" if site == "chicxulub" else "basalt"
    return HERE.parent / f"textures/events/{site}/{prefix}_{frame_key(age)}.png"


def grid(site, age):
    """Distances in km from the site, in plate coordinates (+x east, +y south)."""
    left, top, size = CROPS[site]
    bounds = np.s_[top:top+size//2, left:left+size]
    row, col = np.mgrid[bounds]
    ll = np.column_stack(((col.ravel()+.5)*360/WIDTH-180, 90-(row.ravel()+.5)*360/WIDTH))
    basis = yucatan.axes(age) if site == "chicxulub" else yucatan.local_axes(*INDIA[age])
    v = pm.xyz(ll) @ basis.T
    x, y = (v[:, :2].T * (6371/np.sinc(np.arccos(np.clip(v[:, 2], -1, 1))/np.pi))).reshape(2, *row.shape)
    return bounds, x.astype("f"), -y.astype("f")


def outcrops(model):
    source = (model.exe.parent / "GeoData/FeatureCollections/IgneousProvinces/Johansson_2018"
              / "Johansson_etal_2018_VolcanicProvinces_v2.gpmlz")
    polygons = []
    with gzip.open(source) as stream:
        for _, feature in ElementTree.iterparse(stream):
            if not feature.tag.endswith("}LargeIgneousProvince"):
                continue
            if feature.findtext("{*}name") == "DECCAN TRAPS, WESTERN INDIA":
                for ring in feature.findall(".//{*}posList"):
                    polygons.append(np.fromstring(ring.text, sep=" ").reshape(-1, 2)[:, ::-1])
            feature.clear()
    if len(polygons) != 8:
        raise ValueError("Check Johansson v2 Deccan outlines")
    return polygons


def deccan_mask(model, polygons, age):
    bounds, x, y = grid("deccan-traps", age)
    mask = np.zeros_like(x, "uint8")
    shift = np.int32([bounds[1].start, bounds[0].start])*16
    for polygon in polygons:
        ll = pm.lonlat(pm.xyz(polygon) @ model.stage(0, age, 501).T)
        for ring in pm.paths(ll, WIDTH, True):
            cv2.fillPoly(mask, [ring-shift], 1, shift=4)
    # A schematic progression within mapped outcrops. Start near the southern
    # Malwa Plateau, reach the Western Ghats, then show the preserved province.
    front = 19*np.sin(x/47) + 10*np.cos((y+x)/23) + 5*np.sin(y/11)
    if age == 67:
        mask &= np.hypot((x+10)/172, (y+107)/82) < 1 + front/135
    if age == 66:
        mask &= (y < 365 + .24*x + front) & (x < 390 + front - .3*y)
    # Drop isolated sub-resolution fragments, keep the separate large exposures.
    count, labels, size, _ = cv2.connectedComponentsWithStats(mask)
    keep = size[:, cv2.CC_STAT_AREA] >= 75
    keep[0] = False
    return keep[labels].astype("uint8")


def build_masks(site, view):
    from regional_footprints import save
    left, top, size = CROPS[site]
    if view["origin"] != [left, top] or view["gridWidth"] != WIDTH:
        raise ValueError(f"Incorrect crop for {site}")
    if site == "deccan-traps":
        model = pm.Model.installed()
        polygons = outcrops(model)
    for age in ((66, 65) if site == "chicxulub" else (67, 66, 65)):
        path = footprint_path(site, age)
        if {"file": path.name, "frames": [frame_key(age)]} not in view["masks"]:
            raise ValueError(f"Missing outline for {site} at {age} Ma")
        if site == "chicxulub":
            _, x, y = grid(site, age)
            mask = (np.hypot(x, y) <= CHICXULUB_LOCATOR_KM).astype("uint8")
        else:
            mask = deccan_mask(model, polygons, age)
        save(path, mask, tolerance=.4)


def winter(r):
    """Transport only the original cold grid. Preserve its area-weighted mean."""
    from reconstruct import warp
    if r.age != 66 or r.ages != (65, 70):
        raise ValueError("Impact winter is confined to the 66 Ma reconstruction")
    nodes = earth.temperature(WINTER)
    cells = warp(earth.sample(nodes, 720, 0, 360, nodes=True), r.offsets[0])
    target = np.average(nodes.mean(1), weights=np.sin(np.linspace(0, np.pi, len(nodes))))
    weights = np.sin((np.arange(len(cells))+.5)*np.pi/len(cells))
    cells += target - np.average(cells.mean(1), weights=weights)
    return cells


def flooded_crater(z):
    """Water-filled basin with a subdued peak ring and a broken northern rim."""
    x, y = yucatan.coordinates(66)
    bed = z[yucatan.REGION]
    radius = np.hypot(x, y)
    angle = np.arctan2(y, x)
    r = radius + 3*np.sin(5*angle) + 2*np.cos(8*angle)
    # Keep an open channel to the Gulf and all of the adjusted shelf submerged.
    north = smooth(.2, .92, np.sin(angle+.28))
    floor = -1060 + 420*smooth(0, 83, radius) + 270*np.exp(-((r-40)/12)**2)
    inner = 1-smooth(68, 96, r)
    rim = np.exp(-((r-94)/13)**2)*(1-north)
    basin = bed + (floor-bed)*inner
    result = basin + (-22-basin)*rim
    active = radius < 148
    if (bed[active & (radius < 100)] > 0).any():
        raise ValueError("Restore the marine platform before adding the crater")
    ocean = active & (bed < 0)
    bed[ocean] += ((result-bed)*(1-smooth(116, 145, radius)))[ocean]


def sources(age):
    paths = [footprint_path("deccan-traps", age)]
    if age == 66:
        paths.append(WINTER)
    return {path.relative_to(HERE.parent).as_posix(): digest(path) for path in paths}


# The lobes set differences in tone and texture within the footprint. Their
# order and weathering are visual choices, not a reconstruction of flow units.
SHEETS = (
    (.78, [(-42, -105, 124, 48, -14), (68, -76, 80, 31, 12)]),
    (.47, [(-187, 94, 210, 145, 33), (168, 31, 279, 54, -13)]),
    (.85, [(-94, 178, 213, 86, 67), (22, 56, 184, 39, 3)]),
    (1., [(-191, 170, 144, 48, 82), (-67, 241, 134, 43, 21)]),
    (.88, [(-107, 392, 156, 80, 62), (36, 404, 162, 46, -15)]),
)


def deccan(age, dem, settings, masters):
    bounds, x, y = grid("deccan-traps", age)
    z = dem[bounds]
    mask = cv2.imread(str(footprint_path("deccan-traps", age)), cv2.IMREAD_UNCHANGED)
    if mask is None or mask.shape != x.shape or mask.dtype != np.uint8:
        raise ValueError(f"Rebuild Deccan outlines for {age} Ma")
    # A small part of the rotated outcrops falls offshore in this coastline model.
    rock = (mask >= 128) & (z > 0)
    dy = 2*np.pi*6371/WIDTH
    dx = dy*np.cos(np.deg2rad(INDIA[age][1]))
    edge = cv2.distanceTransform(rock.astype("uint8"), cv2.DIST_L2, 5)*dx
    relief = z - cv2.GaussianBlur(z, (0, 0), 12)
    count, weather = {67: (1, .10), 66: (4, .0), 65: (5, .56)}[age]
    layers = basalt.field(x, y, relief, edge, SHEETS[:count], 501, weather)
    for channel, pixels in masters.items():
        basalt.composite(pixels[bounds], channel, layers, (dx, dy), settings["normal_strength"])


def chicxulub(age, dem, diffuse):
    """Disturbed water, not raised dry land. Leave ocean normals and gloss alone."""
    bounds, x, y = grid("chicxulub", age)
    z = dem[bounds]
    pixels = diffuse[bounds]
    base = pixels.astype("f")/65535
    radius = np.hypot(x, y)
    if age == 65:
        # Clear water. Only a quiet basin remains below the surface.
        depth = smooth(140, 690, -z)*(1-smooth(68, 128, radius))
        colour = mix(base, (8/255, 25/255, 47/255), .58*depth)
    else:
        tile = noise_source(205)

        def noise(km):
            return cv2.remap(tile, x/km, y/km, cv2.INTER_CUBIC, borderMode=cv2.BORDER_WRAP)

        swell, ripple, grain = noise(46), noise(18), noise(7)
        r = radius + 6*swell + 3*ripple
        # A broken shallow rim, darker flooded centre and pale suspended
        # carbonates trailing into the Gulf through the northern opening.
        rim = np.exp(-((r-93)/21)**2)*smooth(0, 90, 90+y-.25*x)
        trail = np.hypot((x+.38*y+16*swell)/114, (y+95)/202)
        plume = (1-smooth(.26, 1.53, trail)) * smooth(-12, 72, r)
        cloud = (.28+.44*smooth(38, 101, r))*(1-smooth(91, 196, r))
        disturbance = saturate(cloud + .54*plume + .34*rim)
        opacity = saturate(disturbance*(.83+.14*swell+.11*ripple+.07*grain))
        sediment = mix((44, 100, 111), (197, 194, 154),
                       saturate(.18+.64*rim+.18*cloud+.13*ripple+.09*grain))
        # Thin, uneven ejecta on the nearest stretches of coast.
        dust = (1-smooth(130, 320, r))*saturate(.6+.17*swell+.12*ripple+.08*grain)
        colour = mix(base, sediment/255, opacity*(z <= 0))
        colour = mix(colour, (156/255, 138/255, 108/255), dust*(z > 0))
    pixels[:] = np.rint(saturate(colour)*65535).astype("uint16")


def decorate(age, dem, settings, masters):
    if dem.shape != (WIDTH//2, WIDTH):
        raise ValueError("K–Pg materials require the registered 8K grid")
    deccan(age, dem, settings, masters)
    if age in (66, 65):
        chicxulub(age, dem, masters["diffuse"])
