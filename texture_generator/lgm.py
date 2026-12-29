"""21 ka glacial reconstruction, including an explicit offline approximation.

See LGM.md for data sources, grid conventions and limits of the estimates.
"""
import hashlib

import cv2
import numpy as np
from netCDF4 import Dataset

import earth
import paleoland
from reference_data import DEM, HERE, SOURCES, TEMP, WORK, digest

AGE = .021
ROOT = SOURCES / "lgm"
ICE = ROOT / "I6_C.VM5a_10min.21.nc"
ATLAS = WORK / "paleomap_original/Map2a Last Glacial Maximum_001.jpg"
ESTIMATES = HERE / "lgm_estimates.npz"
TEMP_GRID, RAIN_GRID = ROOT / "tas.nc", ROOT / "pr.nc"
SEA_FALL = 125  # metres, approximate eustatic change for the offline version


def provenance():
    climate_files = (TEMP_GRID, RAIN_GRID) if has_climate() else (TEMP, ESTIMATES, SOURCES / earth.RAIN)
    return {
        "terrain": "ICE-6G_C 21 ka" if ICE.exists() else "PaleoDEM +125 m, PALEOMAP atlas ice estimate",
        "climate": "annual tas/pr" if has_climate() else "PMIP4 figure estimates, see LGM.md",
        "input_sha256": {p.name: digest(p) for p in (ICE if ICE.exists() else ATLAS, DEM, *climate_files)}
    }


def global_field(ds, name, width):
    """Sample a regular global lat/lon field at cell centres, wrapping longitude."""
    var = ds[name]
    if var.ndim != 2 or var.dimensions[0].lower() not in ("lat", "latitude"):
        raise ValueError(f"{name} must be an annual latitude x longitude grid")
    lat, lon = (np.array(ds[axis][:], dtype=np.float64) for axis in var.dimensions)
    values = np.ma.filled(var[:].astype(np.float32), np.nan)
    if lat[0] < lat[-1]:
        lat, values = lat[::-1], values[::-1]
    dy, dx = 180 / len(lat), 360 / len(lon)
    if (not np.isfinite(values).all() or not np.allclose(np.diff(lon), dx, atol=.0001)
            or not np.allclose(lat, 90 - (np.arange(len(lat)) + .5)*dy, atol=.0001)):
        raise ValueError(f"Expected a complete regular global grid for {name}")
    x = ((np.arange(width, dtype=np.float32)+.5) * 360 / width - 180 - float(lon[0])) / dx
    y = (np.arange(width//2, dtype=np.float32)+.5) * len(lat)*2/width - .5
    return cv2.remap(values, *np.meshgrid(x % len(lon), y.clip(0, len(lat)-1)),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)


def atlas_sheet():
    """Exclude marine pack, pale tundra and labels from the atlas sheet estimate."""
    atlas = cv2.imread(str(ATLAS))
    if atlas is None or atlas.shape != (1800, 3600, 3):
        raise ValueError(f"Expected the north-up 3600x1800 atlas at {ATLAS}")
    # Broad geographic limits keep e.g. ice-free Beringia separate from the
    # Cordilleran sheet. White tones alone include most of the Arctic Ocean.
    areas = [
        [(-160,56),(-155,59),(-148,61),(-143,62),(-141,61),(-138,62),(-136,66),(-132,68),(-125,70),(-121,74),(-116,78),
         (-95,84),(-60,84),(-55,74),(-60,65),(-50,48),(-68,40),(-75,39),
         (-91,37),(-100,42),(-108,47),(-113,47),(-119,46),(-126,48),(-138,56)],
        [(-74,85),(-12,85),(-10,80),(-16,77),(-15,69),(-34,63),(-42,58),(-52,59),(-61,70)],
        [(-26,67),(-13,68),(-12,63),(-25,62)],
        [(-13,59),(-10,52),(-4,51),(2,53),(10,53),(18,51),(26,53),
         (36,55),(42,60),(50,66),(59,68),(61,71),(68,73),(68,76),(57,80),(56,83),(8,82),(0,65)],
        [(-77,-41),(-70,-39),(-69,-50),(-65,-56),(-76,-56)],
        [(-180,-62),(-55,-62),(-43,-69),(40,-68),(100,-64),(180,-67),
         (180,-90),(-180,-90)]
    ]
    limits = np.zeros(atlas.shape[:2], np.uint8)
    for polygon in areas:
        xy = np.array([(1800+10*x, 900-10*y) for x, y in polygon], np.int32)
        cv2.fillPoly(limits, [xy], 1)
    bright = (atlas.min(axis=2) > 156) & (np.ptp(atlas, axis=2) < 29)
    selected = (bright & (limits > 0)).astype(np.uint8)
    for op, size in [(cv2.MORPH_CLOSE, 17), (cv2.MORPH_OPEN, 9)]:
        selected = cv2.morphologyEx(selected, op, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
    # Fill text/outline holes, then soften the digitized margin.
    padded = np.pad(selected, 1)
    cv2.floodFill(padded, None, (0, 0), 2)
    sheet = (padded[1:-1, 1:-1] != 2).astype(np.float32)
    # Blend the Antarctic margin across the date line, keeping the pole solid.
    sheet[1700:] = 1
    return earth.smooth(.28, .72, earth.blur(sheet, 5))


def terrain(width):
    """Signed surface relative to LGM water level and an independent ice mask."""
    if ICE.is_file():
        with ICE.open("rb") as stream:
            if hashlib.file_digest(stream, "md5").hexdigest() != "9443668583800099ce9e865be90e4ad6":
                raise ValueError("Unexpected ICE-6G_C file. Check PMIP4's 21 ka checksum.")
        with Dataset(ICE) as ds:
            z = global_field(ds, "Topo", width)
            ice = global_field(ds, "sftgif", width) / 100
            land = global_field(ds, "sftlf", width) >= 50
        # The model already includes grounded ice elevation and relative sea
        # level. Its floating shelves are ice in the surface and sea in relief.
        z[land] = np.maximum(1, z[land])
        z[~land] = np.minimum(0, z[~land])
        return z, ice

    from topography import repair
    z = earth.load_dem(width, DEM)
    repair(z, 0)
    z += SEA_FALL
    sheet = atlas_sheet()
    # Restrict coarse atlas margins to shallow shelves, not the deep Atlantic.
    # A smoothed distance field approximates domes over submerged basins.
    base = earth.resize(z, 3600, cv2.INTER_AREA)
    # Modern Antarctic bedrock contains deep subglacial basins.
    sheet[:1500] *= earth.smooth(-540, -40, base[:1500])
    sheet[1500:] *= earth.smooth(-3400, -1800, base[1500:])
    binary = np.pad((sheet > .5).astype(np.uint8), ((0, 0), (150, 150)), mode="wrap")
    distance = cv2.distanceTransform(binary, cv2.DIST_L2, 5)[:, 150:-150]
    # Smoothly approach interior elevations. A hard maximum would create
    # a visibly level plateau above the largest ice basins.
    dome = earth.blur(np.sqrt(1 - np.exp(-distance / 88)) * 3400, 4)
    ice = earth.resize(sheet, width)
    surface = earth.resize(dome, width)
    z += (np.maximum(z * .65, surface) - z) * earth.smooth(.04, .94, ice)
    return z, ice


def has_climate():
    if TEMP_GRID.exists() != RAIN_GRID.exists():
        raise ValueError("Provide both annual tas.nc and pr.nc, or neither")
    return TEMP_GRID.is_file()


def fields():
    if has_climate():
        with Dataset(TEMP_GRID) as t, Dataset(RAIN_GRID) as p:
            if t["tas"].units != "K" or p["pr"].units != "kg m-2 s-1":
                raise ValueError("Expected tas in K and pr in kg m-2 s-1")
            temp = global_field(t, "tas", 720) - 273.15
            rain = global_field(p, "pr", 720) * 86400
    else:
        with np.load(ESTIMATES) as grid:
            baseline = earth.sample(earth.temperature(TEMP), 720, 0, 360, nodes=True)
            temp = baseline + earth.sample(grid["anomaly"], 720, 0, 360)
            rain = earth.sample(grid["rain"], 720, 0, 360)
        # The lowest legend bin spans 0-1.5 mm/day. A fixed midpoint greens
        # the Sahara. Use modern GPCP only as a dry-end spatial prior.
        modern = earth.sample(earth.climate()[1] / earth.DAYS.sum(), 720, 0, 360)
        rain *= 1 - (1 - earth.smooth(.75, 1.65, rain)) * (.96 - .96 * earth.smooth(0, 1.1, modern))
    if not (-110 < temp.min() < 0 < temp.max() < 65 and 0 <= rain.min() < rain.max() < 100):
        raise ValueError("Check LGM climate units")
    return {"temperature": (temp, False), "rainfall": (rain, False)}


def prepare(width, settings):
    from topography import MASTER_WIDTH, elevation
    if width != MASTER_WIDTH:
        raise ValueError("Glacial surface and all map types share the master grid")
    z, glacier = elevation(AGE, include_ice=True)
    data = fields()
    temp, rain = data["temperature"][0], data["rainfall"][0]
    lat = np.abs(90 - (np.arange(len(temp), dtype=np.float32)[:, None] + .5) * 180/len(temp))
    pack = earth.smooth(47, 69, lat) * (1 - earth.smooth(-16, 1, temp))
    height, detail = paleoland.detail_fields(z, width, AGE)
    height += (earth.blur(z.clip(min=0), 2) - height) * glacier
    return dict(age=AGE, dem=z, noise=paleoland.noise_source(settings["seed"]),
                climate=(temp, rain, pack), temp_nodes=False, height=height,
                land_detail=paleoland.LandDetail(settings["seed"], AGE, paleoland.analogs()[-1]),
                detail=detail, glacier=glacier, lake=np.broadcast_to(np.float32(0), z.shape),
                land_shader=paleoland.ancient_land)
