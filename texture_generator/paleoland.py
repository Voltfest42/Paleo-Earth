"""Visual reconstructions for prehistoric Earth. No modern geography is transferred."""
from functools import lru_cache
import zipfile

import cv2
import numpy as np
import paratethys
import yucatan
from netCDF4 import Dataset
from PIL import Image

from frames import frame_id
from biomes import LandDetail
from earth import blur, load_dem, resize, sample, saturate, smooth, temperature
from materials import mix, noise_source, terrain_noise
from reference_data import HEIGHT, HERE, SOURCES, TEMP, WORK, digest, marble

RAIN = SOURCES / "paleo_precipitation.zip"
RAIN_SHA256 = "4301dc7abc5aa044e1b1ac920bb07ead767e351b1e724b509cc8600949502e2d"
# Ages refer to the local atlas filenames. A pair denotes a 5 Myr midpoint.
# Use the 6 Ma outline for 5 Ma to keep the 4 Ma Arctic pack out of land ice.
# Trace the larger connected deposits. Small, isolated highlights are handled
# by the separate climate-derived snow layer.
ICE_SOURCES = {age: (age,) for age in (
    10, 15, 20, 25, 30, 35, 40, 45, 255, 260, 270, 275, 280, 290, 295,
    300, 305, 310, 315, 320, 330, 350, 360, 370, 380, 440, 445, 450)}
ICE_SOURCES[5] = (6,)
for midpoint in (265, 285, 325, 335, 345, 355, 365, 375, 385, 435, 455):
    ICE_SOURCES[midpoint] = (midpoint - 5, midpoint + 5)
SHEETS = tuple(sorted(ICE_SOURCES))


def temperature_ages(age):
    # Keep the cold spike out of the background frame and use the same
    # two anchors as scripts/process_climate_data.py. DEM and rain stay at 65.
    if age == 65:
        return (60, 70)
    # The source switches to 10 Myr spacing beyond 450 Ma.
    if age > 450 and age % 10 == 5:
        return (age - 5, age + 5)
    return (age,)


def atlas_path(age):
    path, = (WORK / "paleomap_original").glob(f"*_{age:03}.jpg")
    return path


def paths(age):
    files = [WORK / f"paleodems/{frame_id(age)}_paleodem_{age}.nc",
             *(TEMP.parent / f"{a:03}_temp.csv" for a in temperature_ages(age)),
             RAIN, SOURCES / marble(8, 21600), SOURCES / HEIGHT]
    files.extend(atlas_path(a) for a in ICE_SOURCES.get(age, ()))
    return files


def provenance(age):
    checksums = {name: h for h, name in (line.split() for line in
                 (HERE / "sources.sha256").read_text().splitlines())}
    checksums[RAIN.name] = RAIN_SHA256
    result = {}
    files = paths(age)
    if age in yucatan.REGULAR:
        files.extend(map(yucatan.source, yucatan.CONTROLS))
    for p in files:
        h = digest(p)
        if p.is_relative_to(SOURCES) and h != checksums[p.relative_to(SOURCES).as_posix()]:
            raise ValueError(f"Unexpected version of {p}")
        result[p.relative_to(HERE.parent).as_posix()] = h
    return result


def precipitation(age):
    with zipfile.ZipFile(RAIN) as archive:
        member = f"{age:03}Ma_precip.nc"
        with Dataset(member, memory=archive.read(member)) as ds:
            # Several older files have six empty columns starting at +180.
            if not (np.allclose(ds["lon"][:360], np.arange(-180, 180))
                    and np.allclose(ds["lat"][:], np.arange(-90, 91))):
                raise ValueError(f"Unexpected grid in {member}")
            rain = ds["z"][::-1, :360].filled(np.nan).astype(np.float32)
    if not np.isfinite(rain).all() or rain.min() < 0:
        raise ValueError(f"Missing or invalid rainfall in {member}")
    rain[0] = rain[0].mean()
    rain[-1] = rain[-1].mean()
    # The archive has no unit attribute. Figure 3B in The Cretaceous World
    # labels this field in mm/day. Surface biomes use it as relative moisture.
    return blur(rain, .65)


def sheet(path):
    """Trace ice outlines only. Never transfer atlas colors or line work."""
    age = int(path.stem[-3:])
    img = cv2.imread(str(path))
    if img is None or img.shape != (1800, 3600, 3):
        raise ValueError(f"Expected a 10 px/degree PALEOMAP reference at {path}")
    b, g, r = cv2.split(img)
    lo, hi = cv2.min(b, cv2.min(g, r)), cv2.max(b, cv2.max(g, r))
    bright = ((lo > 150) & (hi - lo < 25)).astype(np.uint8)
    bright[:1100] = 0
    if age in (6, 10):
        # Isolate Greenland from the Arctic, other islands and high mountains.
        area = np.s_[50:320, 1110:1660]
        bright[area] = (lo[area] > 150) & (hi[area] - lo[area] < 25)
    wrapped = cv2.copyMakeBorder(bright, 0, 0, 64, 64, cv2.BORDER_WRAP)
    # Bridge the black borders, then remove small isolated summit highlights.
    for op, size in [(cv2.MORPH_CLOSE, 23), (cv2.MORPH_OPEN, 17)]:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        wrapped = cv2.morphologyEx(wrapped, op, kernel)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(wrapped)
    if age in (305, 445):
        main = (labels == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
        cv2.floodFill(main, None, (0, 0), 2)
        binary = (main[:, 64:-64] != 2).astype(np.float32)
        if binary[-1].mean() < .95 or not .1 < binary.mean() < .28:
            raise ValueError(f"Check the reconstructed sheet margin for {path}")
    else:
        # Some ages have several separate sheets and ice-free sections of
        # the pole. Preserve gaps open to any image edge when filling holes.
        keep = stats[:, cv2.CC_STAT_AREA] >= 6000
        keep[0] = False
        main = cv2.copyMakeBorder(keep[labels].astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT)
        cv2.floodFill(main, None, (0, 0), 2)
        binary = (main[1:-1, 65:-65] != 2).astype(np.float32)
        if not binary.any() or binary.mean() > .28:
            raise ValueError(f"Check the reconstructed ice regions for {path}")
    return blur(binary, 3.2)


def ice_margin(age):
    sources = ICE_SOURCES[age]
    if len(sources) == 1:
        return sheet(atlas_path(sources[0]))

    # Interpolate distances in a south polar projection. A horizontal pixel
    # near the pole represents far less ground than one at the equator.
    axis = np.arange(-720, 721, dtype=np.float32)
    x, y = np.meshgrid(axis, axis)
    u = np.arctan2(x, y) * (1800 / np.pi) + 1799.5
    v = np.minimum(1799.5 - np.hypot(x, y), 1799)

    def distance(a):
        if a not in SHEETS:
            return None
        polar = cv2.remap(sheet(atlas_path(a)), u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
        mask = (polar > .5).astype(np.uint8)
        return (cv2.distanceTransform(mask, cv2.DIST_L2, 5)
                - cv2.distanceTransform(1 - mask, cv2.DIST_L2, 5))

    first, second = map(distance, sources)
    # Retreat to half the maximum interior distance next to an ice-free age.
    if first is None:
        first = -.5 * second.max()
    if second is None:
        second = -.5 * first.max()
    lon = (np.arange(3600, dtype=np.float32) - 1799.5) * (np.pi / 1800)
    radius = np.arange(719.5, 0, -1, dtype=np.float32)[:, None]
    margin = np.zeros((1800, 3600), np.float32)
    margin[-720:] = cv2.remap((first + second > 0).astype(np.float32),
                              720 + radius * np.sin(lon), 720 + radius * np.cos(lon),
                              cv2.INTER_LINEAR)
    return blur(margin, 3.2)


def periodic(tile, fade=42):
    """Crossfade opposite margins before mapping a residual onto a sphere."""
    for axis in (0, 1):
        a = tile.swapaxes(0, axis)
        w = smooth(0, 1, np.linspace(0, 1, fade, dtype=np.float32))[:, None]
        a[:fade] = a[-fade:] * (1 - w) + a[:fade] * w
        tile = a[:-fade].swapaxes(0, axis)
    return np.ascontiguousarray(tile)


@lru_cache(maxsize=1)
def analogs():
    # Keep local contrast only. The samples supply spatial frequencies and
    # irregular rock, sediment and canopy detail, never a modern color map.
    photo = cv2.imread(str(SOURCES / marble(8, 21600)), cv2.IMREAD_GRAYSCALE)
    def crop(src, lat, lon, n):
        y, x = (90-lat)*60, (180+lon)*60
        return src[y-n:y+n, x-n:x+n].astype(np.float32)
    def residual(tile, sigma):
        base = cv2.GaussianBlur(tile, (0, 0), sigma)
        delta = tile - base
        return periodic(np.clip(delta / max(.1, delta.std()), -3, 3))
    dry = residual(crop(photo, 22, 10, 390), 41)
    dune = residual(crop(photo, 22, -4, 358), 40)
    clay = residual(crop(photo, -24, 134, 310), 28)
    forest = residual(crop(photo, 2, 22, 330), 18)
    pale = residual(crop(photo, 24, 27, 290), 32)
    scrub = residual(crop(photo, -19, 21, 264), 19)
    canopy = residual(crop(photo, -5, -64, 305), 17)
    gravel = residual(crop(photo, -25, 122, 300), 22)
    del photo
    old_limit = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = 21600 * 10800
        with Image.open(SOURCES / HEIGHT) as im:
            mountains = residual(crop(np.asarray(im), 32, 96, 410), 18)
    finally:
        Image.MAX_IMAGE_PIXELS = old_limit
    tiles = {"sand": (1, (dry, dune, pale)), "stone": (2, (clay, gravel)),
             "canopy": (3, (forest, canopy, scrub))}
    return dry, clay, forest, mountains, dune, tiles


def detail_fields(dem, width, age):
    """Small-scale synthetic relief never changes the signed elevation mask."""
    dry, clay, forest, mountains, dune, _ = analogs()
    height = blur(np.clip(dem, 0, 5600), max(.65, width / 6600))
    detail = np.zeros((*height.shape, 3), np.int8)
    lon = np.deg2rad((np.arange(width, dtype=np.float32)+.5) * 360 / width - 180)
    for y in range(0, width//2, 128):
        # Skip columns of open water in this stripe. Test after smoothing so
        # every positive height used by coastal normal vectors is retained.
        block = height[y:y+128]
        active = (block > 0).any(axis=0)
        if not active.any():
            continue
        h = np.ascontiguousarray(block[:, active])
        lat = np.deg2rad(90 - (np.arange(y, y+len(h), dtype=np.float32)+.5)[:, None] * 360 / width)
        # Retain the reviewed relief and mask coordinates. Visible biome
        # detail gets its own time-varying coordinates after mask evaluation.
        drift = lon[active] + np.float32(age * .0018)
        a = lat + .006 * terrain_noise(clay, lat, drift, 36)
        b = drift + .008 * terrain_noise(dry, lat, drift, 39)
        ridges = terrain_noise(mountains, a, b, 3.9)
        ridges += .41 * terrain_noise(mountains, lat, drift, 2.35)
        h += (12 + 44 * smooth(40, 750, h) + 148 * smooth(480, 2100, h)) * ridges * smooth(0, 110, h)
        np.maximum(h, 0, out=h)
        block[:, active] = h
        for c, (src, length) in enumerate(((dry, 5.4), (clay, 3.8), (forest, 3.5))):
            field = terrain_noise(src, a, b, length)
            if c == 0:
                # A second mineral sample breaks up repeated rock formations.
                alternate = terrain_noise(dune, a, b + .71, 4.35)
                weight = smooth(-.95, .95, np.sin(2.4 * lat) + .36 * np.sin(5 * drift) * np.cos(lat))
                field = (field * (1 - weight) + alternate * weight) / np.hypot(weight, 1 - weight)
            if c == 1:
                field = .78 * field + .47 * ridges
            detail[y:y+len(h), active, c] = np.clip(field * 36, -127, 127).astype(np.int8)
    return height, detail


def prepare(age, width, settings, *, noise_maps=None):
    files = paths(age)
    dem = yucatan.regular_dem(age, width) if age in yucatan.REGULAR else load_dem(width, files[0])
    paratethys.restore(dem, age)
    temp = temperature(files[1])
    if len(temperature_ages(age)) == 2:
        temp = .5 * (temp + temperature(files[2]))
    rain = precipitation(age)
    margin = ice_margin(age) if age in SHEETS else None
    return prepare_fields(age, width, settings, dem, temp, rain, margin, noise_maps=noise_maps)


def prepare_fields(age, width, settings, dem, temp, rain, margin, *, nodes=True, noise_maps=None):
    """Share the same material synthesis with reconstructed time slices."""
    # Illustrative annual sea-ice concentration, separate from the atlas sheet.
    # A cold ocean needs a polar location as well as a low temperature.
    latitude = (np.linspace(90, -90, 181, dtype=np.float32) if nodes else
                90 - (np.arange(len(temp), dtype=np.float32)+.5)*180/len(temp))[:, None]
    pack = smooth(52, 74, np.abs(latitude)) * (1 - smooth(-19, 1.5, temp))
    if nodes:
        pack = .25 * (pack[:-1] + pack[1:] + np.roll(pack[:-1] + pack[1:], -1, 1))
    empty = np.broadcast_to(np.float32(0), dem.shape)
    glacier = empty
    height, detail = detail_fields(dem, width, age)
    if margin is not None:
        glacier = resize(margin, width)
        # Smooth dome over submerged basins. Avoid following bedrock ridges
        # and avoid a vertical wall at the perimeter.
        interior = blur(resize(margin, 720, cv2.INTER_AREA), 8)
        dome = resize(smooth(.4, 1, interior), width)
        height += (260 + 2150 * dome - height) * smooth(.05, .95, glacier)
    coastal = resize((dem > 0).astype(np.float32), 1440, cv2.INTER_AREA)
    coastal = resize(smooth(0, .54, blur(coastal, 4)), width)
    return dict(age=age, dem=dem, noise=noise_source(settings["seed"]), noise_maps=noise_maps,
                climate=(temp, rain, pack),
                coastal=coastal, land_detail=LandDetail(settings["seed"], age, analogs()[-1]),
                temp_nodes=nodes, rain_nodes=nodes, height=height, detail=detail, glacier=glacier, lake=empty,
                land_shader=ancient_land)


def ancient_land(inputs, settings, band, mask, above, t, rain, h, rugged, variability, fine):
    age = inputs["age"]
    sand, stone, canopy = cv2.split(inputs["detail"][band].astype(np.float32) / 36)
    # Rainfall and temperature set the regional balance. Local relief and
    # sediment texture break up the edges of the coarse climate cells.
    warmth = t - .0025 * np.maximum(0, h - 650)
    frost = 1 - smooth(-14, 3, warmth + 3.8 * variability + 2.4 * stone + 1.7 * sand)
    # Reduce sensitivity to narrow precipitation bands over very cold ground.
    persistence = np.maximum(1 - smooth(-33, -10, warmth), smooth(.12, 1.8, rain))
    snow = mask("snow", frost * (.26 + .51 * persistence), above)
    # A short winter can spread snow without turning warm deserts into grassland.
    if "background_temperature" in inputs:
        t = sample(inputs["background_temperature"], h.shape[1], band.start, band.stop)
        warmth = t - .0025 * np.maximum(0, h - 650)
    heat = smooth(6, 32, warmth)
    moisture = rain / np.clip(.94 + .067 * warmth, .75, 4.1)
    moisture *= np.clip(1 + .18 * variability - .09 * sand - .075 * stone, .38, 1.65)
    arid = mask("aridity", (1 - smooth(.15, .81, moisture)) * (.56 + .44 * heat), above)
    grows = smooth(-10, 6, warmth) * (1 - smooth(34, 47, warmth) * .8)
    # Effective visible cover, not a reconstruction of plant taxa or LAI.
    if "background_temperature" in inputs:
        grows *= .52  # Illustrative loss of visible green cover during impact winter
    elif age >= 445:
        grows *= 0
    elif age > 350:
        # Interpolate effective cover between the reviewed end members:
        # mineral terrain at 445 Ma, moist lowlands at 390 Ma, full cover
        # potential at 350 Ma. Climate still determines the local values.
        early = .61 * (1 - .75 * smooth(180, 1050, h)) * smooth(.4, 1.25, moisture)
        if age >= 390:
            grows *= early * smooth(445, 390, age)
        else:
            grows *= early + (1 - early) * smooth(390, 350, age)
    elif 240 < age < 260:
        grows *= .82 if age == 250 else .91
    plants = grows * smooth(.19, 1.10, moisture) * (1 - .47 * smooth(1350, 3200, h))
    vegetation = mask("vegetation", plants, above)
    rock = mask("rock", saturate(.61 * rugged + .71 * smooth(630, 2250, h)
                + .10 * stone) * (1 - .58 * vegetation), above)

    # Only albedo evolves. Do not feed the material animation back into the
    # climate, snow, land boundaries, roughness or normal strength.
    relief = stone
    sand, stone, canopy, variability, habitat = inputs["land_detail"].sample(above, band.start)
    stone = stone + (relief - stone) * rock
    # Dry and wet mineral surfaces remain distinct even before vascular plants.
    iron = smooth(-1.7, 1.95, .96 * stone - .46 * sand + .6 * variability)
    earth = mix((110, 97, 78), (134, 92, 63), iron * heat)
    earth = mix(earth, (79, 74, 62), .73 * smooth(.48, 1.7, moisture))
    desert = mix((223, 195, 154), (165, 105, 61), .82 * iron)
    soil = mix(earth, desert, arid)
    grassless = mix((99, 97, 65), (83, 91, 48), heat)
    forest = mix((54, 68, 51), (33, 56, 27), heat)
    forest = mix(forest, (86, 87, 50), .45 * smooth(.25, 2.3, stone + .5 * sand + .44 * habitat))
    green = mix(grassless, forest, smooth(.18, .98, vegetation))
    land = mix(soil, green, smooth(.01, .92, vegetation))
    outcrop = mix((93, 88, 82), (154, 138, 108), heat)
    land = mix(land, outcrop, rock)
    mineral = .105 * sand + .056 * stone
    modulation = mineral + (canopy * .105 + .046 * stone - mineral) * vegetation
    modulation += .04 * variability + .047 * rock * stone
    land *= np.clip(1 + settings["detail"] * modulation - .12 * rugged, .48, 1.55)[..., None]
    return land, snow, vegetation, arid, rock
