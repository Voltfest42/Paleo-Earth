"""Inputs for the Quaternary generator. Ages are integer years BP, never Ma.

Coordinates are north-up, pixel-centred, west to east from the antimeridian.
Grids at different resolutions cover exactly the same globe.
"""
from functools import lru_cache

import cv2
import numpy as np
from netCDF4 import Dataset

import earth
from recent_schedule import DIRECT_END, MAX_YEAR
from recent_sources import (ROOT, ICE, ETOPO, GEOTIFF, TIFF_SHA, BIO, BIO_MD5, THICK,
                            THICK_SHA, check_nc, check_tiff)
from reference_data import DEM, HERE, SOURCES, TEMP, digest, marble
from topography import repair

AGES = (*range(0, 21001, 500), *range(22000, 26001, 1000))
OLDER_DATES = (*range(27_000, 32_000, 1_000), *range(32_000, DIRECT_END+1, 2_000))
SEA = HERE / "recent_sea_level.csv"
SEA_EXTENSION = HERE / "recent_sea_level_27_100.csv"
SEA_STACK = HERE / "pleistocene_sea_level.csv"
VOLUMES = HERE / "pleistocene_volume.csv"
CLIMATE_WIDTH = 720


def bracket(age, dates):
    if not dates[0] <= age <= dates[-1]:
        raise ValueError(f"{age} outside input dates {dates[0]}–{dates[-1]}")
    i = int(np.searchsorted(dates, age))
    if dates[i] == age:
        return age, age, 0.
    lo, hi = dates[i-1], dates[i]
    return lo, hi, (age-lo)/(hi-lo)


def ice_name(age):
    if age not in AGES:
        raise ValueError("Not a native ICE-6G_C date")
    return f"I6_C.VM5a_10min.{age/1000:g}.nc"


@lru_cache(maxsize=1)
def volume_series():
    rows = np.loadtxt(VOLUMES, delimiter=",")
    if (rows.shape != (MAX_YEAR//1000+1, 5) or not np.isfinite(rows).all()
            or not np.array_equal(rows[:, 0], np.arange(len(rows)))
            or not (rows[21, 4] > 100 and rows[21, 1] < -10)):
        raise ValueError("Unexpected age, sign or units in the Bintanja & van de Wal series")
    return rows


@lru_cache(maxsize=1)
def sea_curve():
    dates, metres = np.vstack([np.loadtxt(path, delimiter=",") for path in (SEA, SEA_EXTENSION, SEA_STACK)]).T
    if not np.array_equal(dates, np.arange(6, 799)) or not np.isfinite(metres).all():
        raise ValueError("Unexpected Spratt & Lisiecki subset")
    # RSL is the amount of water stored as excess ice, positive at the LGM.
    older = volume_series()[799:]
    # The raw stack puts the present at +8.49 m. Anchor to actual modern
    # zero through a short, illustrative late-Holocene ramp instead.
    return np.r_[0, 4000, dates*1000, older[:, 0]*1000], np.r_[0, -1, metres, -older[:, 4]]


def sea_level(age):
    """Signed global reference. Never subtract it from a PMIP surface."""
    if not 0 <= age <= MAX_YEAR:
        raise ValueError("Outside Pleistocene sea-level coverage")
    return float(np.interp(age, *sea_curve()))


def verified(path, expected):
    value = digest(path)
    if value != expected:
        raise ValueError(f"Unexpected data revision or damaged file: {path.name}")
    return value


def resize(a, width, nearest=False):
    """Cell centres, wrapping longitude only. Never create a repeated edge."""
    if a.shape == (width//2, width):
        return a
    if not nearest and width < a.shape[1]:
        return earth.resize(a, width, cv2.INTER_AREA)
    if nearest:
        return earth.resize(a, width, cv2.INTER_NEAREST_EXACT)
    return earth.sample(a, width, 0, width//2)


def grid(ds, name, key=None, *, missing=False):
    var = ds[name]
    if var.ndim != (2 if key is None else 3):
        raise ValueError(f"Unexpected dimensions for {name}: {var.dimensions}")
    y, x = var.dimensions[-2:]
    if y.lower() not in ("lat", "latitude", "y") or x.lower() not in ("lon", "longitude", "x"):
        raise ValueError(f"Unexpected spatial axes {y}, {x}")
    lat, lon = (np.asarray(ds[n][:], np.float64) for n in (y,x))
    h, w = len(lat), len(lon)
    if missing and (h, w) == (300, 720):
        # The pastclim Beyer distribution ends at 60 S. Add explicit
        # missing cells here, never stretch the grid to the South Pole.
        if not np.allclose(lat, -59.75+np.arange(300)*.5):
            raise ValueError("Unexpected Beyer latitude registration")
        lat = np.arange(-89.75,90.,.5)
        h = 360
    step = 360/w
    if (w != h*2 or min(h, w) < 2 or not np.isfinite(lon).all()
            or not np.allclose(np.diff(lon), step, atol=5e-5, rtol=0)
            or not np.allclose(np.sort(lat), -90+(np.arange(h)+.5)*step, atol=5e-5, rtol=0)
            or not (np.all(np.diff(lat)>0) or np.all(np.diff(lat)<0))):
        raise ValueError(f"{name} must be a regular global grid with cell-centred latitudes")
    data = var[:] if key is None else var[key]
    a = np.ma.filled(data.astype(np.float32, copy=False), np.nan)
    if missing and a.shape[0] < h:
        a = np.pad(a, ((h-len(a),0),(0,0)), constant_values=np.nan)
    if not missing and not np.isfinite(a).all():
        raise ValueError(f"Missing values in {name}")
    if lat[0] < lat[-1]:
        a = a[::-1]
    # The PMIP first sample is centred on 0 degrees longitude, half a cell
    # west of a standard pixel centre. Account for it before resampling.
    shift = (-180 + .5*step - lon[0])/step
    if abs(shift-round(shift)) < .001:
        return np.roll(a, -round(shift), axis=1) if round(shift) else np.ascontiguousarray(a)
    if abs(shift - np.floor(shift) - .5) > .001:
        raise ValueError(f"Unexpected longitude origin in {name}")
    a = np.roll(a, -int(np.floor(shift)), axis=1)
    if name in ("sftlf", "sftgif"):
        return a  # nearest native sample, western tie break
    return .5 * (a + np.roll(a, -1, axis=1))


def ice_grid(path):
    pmip = path.name in ICE
    check_nc(path, ICE[path.name] if pmip else None)
    with Dataset(path) as ds:
        z, orog, land, ice = (grid(ds, k) for k in ("Topo", "Orog", "sftlf", "sftgif"))
    if (z.shape != ((1080, 2160) if pmip else (180,360)) or not (-12500 < z.min() < -3000 and 3000 < z.max() < 10000)
            or not all(np.isin(a, [0,100]).all() for a in (land, ice))):
        raise ValueError(f"Unexpected PMIP4 fields in {path}")
    return z, orog, land > 50, ice > 50


def fill(field, valid):
    """Extend adjacent valid cells over data gaps, without crossing either pole."""
    if not valid.any():
        raise ValueError("No valid cells")
    out = np.where(valid, field, 0).astype(np.float32)
    count = valid.astype(np.float32)
    for sigma in (1, 3, 10, 30, 90):
        if count.all():
            break
        den = earth.blur(count, sigma)
        add = (count == 0) & (den > .01)
        out[add] = earth.blur(out, sigma)[add] / den[add]
        count[add] = 1
    if not count.all():
        raise ValueError("Spatial data gap too large")
    return out


def displacement(present, past):
    z0, _, _, ice0 = present
    z, _, _, ice = past
    # Subtracting two ice surface elevations here would produce false seas
    # where ice recedes. Infer only the slowly varying ice-free displacement.
    return earth.blur(fill(z-z0, ~(ice | ice0)), .8)


def margin(inside):
    """Signed pixel distance on a cylindrical grid for moving ice margins."""
    pad = min(256, inside.shape[1]//2)
    mask = np.pad(inside.astype(np.uint8), ((0,0), (pad,pad)), mode="wrap")
    def dist(a):
        return cv2.distanceTransform(a, cv2.DIST_L2, 5)[:, pad:-pad].clip(0, pad)
    return dist(mask) - dist(1-mask)


def enclosed_basins(bed):
    """Keep isolated below-sea-level basins out of the global sea-level shift."""
    water = np.asarray(bed <= 0, np.uint8)
    if not water.any():
        return water.astype(bool)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(water, connectivity=4)
    main = 1 + np.argmax(stats[1:,cv2.CC_STAT_AREA])
    sea = np.zeros(n, bool)
    sea[main] = True
    west, east = labels[:,0], labels[:,-1]
    cross = (west > 0) & (east > 0)
    west, east = west[cross], east[cross]
    while True:
        split = sea[west] != sea[east]
        if not split.any():
            break
        sea[west[split]] = sea[east[split]] = True
    return (water != 0) & ~sea[labels]


def coarse_bed():
    """Approximate slopes in the PaleoDEM's 40 m shelf bins for offline tests."""
    z = earth.load_dem(3600)
    repair(z, 0)
    # A perfectly flat 0 m shelf otherwise emerges in full at 1 year BP.
    # Only interpolate within existing shallow contours. Treat the zero
    # contour as water, consistent with the installed surface generator.
    raw = z.copy()
    for level in (0, -40, -80, -120):
        cells = raw == level
        shallow = -margin(raw > level)[cells]
        deep = -margin(raw < level)[cells]
        z[cells] = level - 40 * shallow / (shallow + deep)
    return z


def read_bed(width):
    """The static GeoTIFF and THREDDS NetCDF represent the same NOAA grid."""
    path = ROOT / GEOTIFF
    if path.exists():
        z = check_tiff(path, decode=True)
    else:
        path = ROOT / ETOPO
        if not path.exists():
            raise FileNotFoundError("Run fetch-terrain.cmd to download ETOPO or select --paleo-dem for a test")
        check_nc(path)
        with Dataset(path) as ds:
            if ds["z"].shape != (10800,21600):
                raise ValueError("Expected NOAA 60 arcsec bedrock")
            z = grid(ds, "z")
    if not (-12000 < z.min() < -7000 and 4500 < z.max() < 9600):
        raise ValueError("Check NOAA relief range")
    return resize(z, width), path


def pmip_terrain(bed, present, past, older=None, t=0.):
    """Use changing local relative sea level off-ice, model surface on ice."""
    _, orog, grounded, ice = past
    change = displacement(present, past)
    if older is not None:
        _, orog2, grounded2, ice2 = older
        change += (displacement(present, older) - change)*t
        orog = orog*(1-t) + orog2*t
        ice = margin(ice)*(1-t) + margin(ice2)*t > 0
        grounded = margin(grounded)*(1-t) + margin(grounded2)*t > 0
    width = bed.shape[1]
    relief = bed + resize(change, width)
    cap = resize(ice.astype(np.uint8), width, True).astype(bool)
    land = resize(grounded.astype(np.uint8), width, True).astype(bool)
    ice_height = resize(orog, width)
    relief[cap & land] = np.maximum(1., ice_height[cap & land])
    relief[cap & ~land] = np.minimum(-1., relief[cap & ~land])
    return relief, cap, np.where(cap, np.maximum(1., ice_height), 0.)


def climate_time(ds, var):
    """Convert explicit kyr/yr BP or a CF year origin to years before 1950."""
    axis = ds[var].dimensions[0]
    time = ds[axis]
    units = getattr(time, "units", "").lower().strip()
    values = np.asarray(time[:], np.float64)
    if units == "years since present":
        years = -values
    elif "since" in units:
        unit, origin = units.split("since")
        start = float(origin.strip().split("-")[0]) if not origin.strip().startswith("-") else None
        if start is None or not unit.strip().startswith("year"):
            raise ValueError(f"Unsupported time origin: {units}")
        years = 1950 - start - values
    elif "year" in units or units.startswith(("yr", "ka", "kyr")):
        years = values * (1000 if units.startswith(("ka","kyr")) else 1)
        if np.max(years) <= 0:
            years = -years
    else:
        raise ValueError(f"Missing or unsupported climate time units: {units}")
    if (not np.allclose(years, np.rint(years)) or len(np.unique(years)) != len(years)
            or min(years) != 0 or max(years) < DIRECT_END):
        raise ValueError(f"Incomplete or ambiguous ages: {units}")
    return {int(round(y)): i for i, y in enumerate(years)}


class Climate:
    """Retain the project's modern baseline and apply terrestrial anomalies."""
    def __init__(self):
        self.baseline = earth.climate()
        temp, rain, _ = self.baseline
        w = CLIMATE_WIDTH
        self.today = (earth.sample(temp, w, 0, w//2, nodes=True), resize(rain, w))
        self.files = [TEMP, SOURCES / earth.RAIN]
        self.series = {}
        path = ROOT / BIO
        check_nc(path, BIO_MD5)
        self.files.append(path)
        with Dataset(path) as ds:
            if ds["biome"].biome_28 != "Land ice":
                raise ValueError("Unexpected Beyer ice classification")
            for code in ("bio1", "bio12", "biome", "npp"):
                var = next((v for v in ds.variables if v.lower().replace("_","") == code), None)
                if var is None:
                    raise ValueError(f"Missing {code} in {path}")
                self.series[code] = (path, var, climate_time(ds, var))

    @lru_cache(maxsize=16)
    def read(self, code, year):
        path, var, indices = self.series[code]
        with Dataset(path) as ds:
            a = grid(ds, var, indices[year], missing=True)
            units = getattr(ds[var], "units", "").lower()
        if a.shape != (360, 720) or np.isfinite(a).mean() < .08:
            raise ValueError(f"Unexpected {code} coverage")
        if code == "biome":
            return a
        if code == "npp":
            if units != "grams carbon per metre^2" or not (0 <= np.nanmin(a) < 500 < np.nanmax(a) < 5000):
                raise ValueError("Unexpected Beyer productivity values")
            return a
        # This specific MD5-verified pastclim version omits BIO1/12 units.
        # The published codebook gives degrees C and mm/year.
        if code == "bio1":
            if units in ("kelvin", "k"):
                a -= 273.15
            elif units and "c" not in units:
                raise ValueError(f"Unexpected temperature units {units}")
            if not (-100 < np.nanmin(a) < 0 < np.nanmax(a) < 60):
                raise ValueError("Temperature out of range")
        elif (units and "mm" not in units) or not (0 <= np.nanmin(a) < 100 < np.nanmax(a) < 25000):
            raise ValueError(f"Expected annual rainfall in mm, found {units}")
        return a

    def at(self, age):
        results = []
        valid = np.ones_like(self.today[0], bool)
        for code, baseline in zip(("bio1","bio12"), self.today):
            a, b, t = bracket(age, sorted(self.series[code][2]))
            ref, left, right = (self.read(code, y) for y in (0, a, b))
            delta = (left-ref)*(1-t) + (right-ref)*t
            common = np.isfinite(delta)
            # Extend nearby anomalies over shelves. Where the source itself
            # covers a newly exposed shelf, use its absolute value instead.
            field = baseline + fill(delta, common)
            shelf = ~np.isfinite(ref) & np.isfinite(left) & np.isfinite(right)
            field[shelf] = left[shelf]*(1-t) + right[shelf]*t
            valid &= common | shelf
            results.append(field)
        results[1] = np.maximum(0., results[1])
        return *results, valid


class Thickness:
    """University of Toronto archived stgit. The file header says ICE-6G_D."""
    def __init__(self):
        path = ROOT / THICK
        self.sha = verified(path, THICK_SHA)
        with Dataset(path) as ds:
            self.model = ds.Model
            if ds["stgit"].units != "m" or ds["Time"].units != "Ka":
                raise ValueError("Check Toronto units")
            years = [int(round(float(t)*1000)) for t in ds["Time"][:]]
            self.native = {year: grid(ds, "stgit", i) for i,year in enumerate(years)
                           if 0 <= year <= DIRECT_END}
        self.dates = sorted(self.native)
        if (not set(AGES + OLDER_DATES).issubset(self.dates) or len(years) != len(set(years))
                or any(not (a.shape == (180,360) and a.min() == 0 and 3000 < a.max() < 6000)
                       for a in self.native.values())):
            raise ValueError("Incomplete or invalid Toronto ice fields")

    def at(self, age):
        a,b,t = bracket(age, self.dates)
        return self.native[a]*(1-t) + self.native[b]*t


def drivers(age):
    """Interpolate scalar reconstructions. Tsurf refers to land north of ~45N."""
    series = volume_series()
    return tuple(float(np.interp(age / 1000, series[:, 0], col)) for col in series[:, 1:].T)


@lru_cache(maxsize=256)
def analogue_dates(age):
    """Select a climate and a non-regional ice analogue, in years BP.

    The weighting is a visual approximation. No Arctic temperature anomaly
    is added directly to tropical climate, and no RGB frames are blended.
    """
    if age <= DIRECT_END:
        return age, age
    temp = drivers(age)[0]
    cold = np.clip(temp / drivers(21000)[0], 0, 1)
    sea = np.clip(sea_level(age) / sea_level(21000), 0, 1)
    dates, height = sea_curve()
    def analogue(fraction):
        # 0..21 ka is monotonic on the anchored global reference curve.
        use = dates <= 21000
        return int(round(np.interp(fraction * -sea_level(21000), -height[use], dates[use])))
    return analogue(.65 * sea + .35 * cold), analogue(sea)


@lru_cache(maxsize=2)
def sectors(width):
    """Smooth weights for two northern sectors, leaving a global remainder."""
    lat = 90 - 360 * (np.arange(width//2, dtype=np.float32)[:, None] + .5) / width
    lon = 360 * (np.arange(width, dtype=np.float32)[None, :] + .5) / width - 180
    north = earth.smooth(33, 45, lat)
    # Centre transitions over the Atlantic and the Bering Strait. Use a
    # wrapped distance so the weights meet across the antimeridian.
    west = 1 - earth.smooth(63, 81, np.abs((lon + 98 + 180) % 360 - 180))
    return north * (1-west), north * west


class IceAnalogues:
    """Match the two regional volume fractions to dated deglaciation shapes."""
    def __init__(self, thickness):
        self.dates = [year for year in thickness.dates if year <= 21000]
        # Integrate excess thickness using equal-angle cell areas. The two
        # models disagree on absolute SLE, so normalise each region to its
        # own glacial reference instead of equating their absolute volumes.
        weights = np.sin(np.deg2rad(np.arange(180) + .5))[:, None]
        present = thickness.at(0)
        self.curves = []
        for region in sectors(360):
            curve = np.array([np.sum(weights*region*(thickness.at(y)-present)) for y in self.dates])
            curve = np.maximum.accumulate(curve)
            if curve[-1] <= 0:
                raise ValueError("No reference ice growth in sector")
            self.curves.append(curve / curve[-1])

    def dates_for(self, age):
        if age <= DIRECT_END:
            return (age, age, age)
        def match(volume, maximum, curve):
            if volume <= 0:
                return 0
            return int(round(np.interp(volume / maximum, curve, self.dates)))
        eas, nam = (match(v, peak, curve) for v, peak, curve in
                    zip(drivers(age)[1:3], drivers(21000)[1:3], self.curves))
        return eas, nam, analogue_dates(age)[1]

    @staticmethod
    def combine(read, years):
        eas, nam, other = map(read, years)
        east, west = sectors(other.shape[1])
        return other + east*(eas-other) + west*(nam-other)


class RegionalIce:
    """Beyer land-ice margins with Toronto thickness, including Antarctic change."""
    def __init__(self, climate, width, *, retain_colour=False):
        self.climate = climate
        self.width = width
        self.thickness = Thickness()
        self.dates = sorted(climate.series["biome"][2])
        annual = earth.annual_land(width)
        self.modern = annual[2] >= .5
        if retain_colour:
            self.colour, self.snow, _, self.lakes = annual
        self.height = earth.relief(width)
        self._margin = lru_cache(maxsize=10)(self._at_date)
        self.analogues = IceAnalogues(self.thickness)
        self.base = resize(self._margin(0), width)

    def _at_date(self, year):
        field = self.climate.read("biome", year)
        if not (field == 28).any():
            raise ValueError(f"No ice at {year} BP")
        mask = field == 28
        # The southernmost 30 degrees are missing in Beyer, not ice free.
        mask[-60:] = resize(self.thickness.at(year), 720)[-60:] > 50
        # Round corners of the coarse biome cells on their native grid.
        return earth.blur(margin(mask), 1.15)

    def _distance(self, age):
        a, b, t = bracket(age, self.dates)
        # Move the zero crossing rather than fading opaque ice in place.
        return self._margin(a)*(1-t) + self._margin(b)*t

    def thickness_at(self, age):
        if age <= DIRECT_END:
            return self.thickness.at(age)
        return self.analogues.combine(self.thickness.at, self.analogues.dates_for(age))

    def terrain(self, bed, age):
        dist = (self._distance(age) if age <= DIRECT_END else
                self.analogues.combine(self._distance, self.analogues.dates_for(age)))
        now = self.base
        past = resize(dist, self.width)
        cap = self.modern.copy()
        thickness = self.thickness_at(age)
        metres = resize(thickness, self.width)
        change = resize(thickness - self.thickness.at(0), self.width)
        # A modern coarse ice pixel may already span a narrow open-water
        # channel in the satellite mask. Preserve it until growth is substantial.
        # Otherwise today's fjords cut straight through the glacial ice sheet.
        cap[(past > 0) & ((now <= 0) | (change > 100))] = True
        cap[(past <= 0) & (now > 0)] = False
        relief = bed - sea_level(age)
        # Downscale surface height, not the bedrock texture, inside major
        # ice sheets. A hydrostatic estimate gives a separate floating mask.
        smooth_bed = resize(resize(relief, 360), self.width)
        surface = np.maximum(metres + smooth_bed, metres * .108)
        surface[self.modern] = (self.height + change)[self.modern]
        surface = np.maximum(surface, relief)
        grounded = cap & (relief + .892*metres > 0)
        relief[grounded] = np.maximum(1., surface[grounded])
        return relief, cap, np.where(cap, np.maximum(1., surface), 0.)


class Reconstruction:
    """One explicit source selection per run. No automatic fallback by age."""
    def __init__(self, width=2048, *, paleo_dem=False, ice_source="beyer", retain_colour=False):
        if not isinstance(width, int) or width % 2 or not 512 <= width <= 8192:
            raise ValueError("Expected an even width between 512 and 8192")
        self.width = width
        self.climate = Climate()
        self.ice_source = ice_source
        self.sources = {"bed": "0 Ma PaleoDEM (test only)" if paleo_dem else "ETOPO 2022 bedrock 60 arcsec",
                        "ice": ice_source,
                        "climate": "Beyer 2020 land anomalies"}
        paths = [SEA, SEA_EXTENSION, SEA_STACK, VOLUMES, DEM, *self.climate.files]
        modern = earth.load_dem(width)
        repair(modern, 0)
        self.project_land = modern > 0
        if paleo_dem:
            self.bed = resize(coarse_bed(), width)
        else:
            self.bed, path = read_bed(width)
            paths.append(path)
        self.enclosed = enclosed_basins(self.bed)
        self.modern_land = (self.bed > 0) | (self.enclosed & self.project_land)
        if ice_source == "beyer":
            self.regional = RegionalIce(self.climate, width, retain_colour=retain_colour)
            self.sources["ice"] = "Beyer class 28 + Toronto stgit (" + self.regional.thickness.model + " header)"
            paths.append(ROOT / THICK)
            paths.extend([SOURCES / earth.HEIGHT, *(SOURCES / marble(i) for i in range(1,13))])
        elif ice_source == "pmip":
            self.present = ice_grid(ROOT / ice_name(0))
            self.sources["ice"] = "PMIP4 ICE-6G_C"
            paths.append(ROOT / ice_name(0))
        else:
            raise ValueError("Unknown ice source")
        self.hashes = {path.name: digest(path) for path in paths}
        if GEOTIFF in self.hashes and self.hashes[GEOTIFF] != TIFF_SHA:
            raise ValueError("Unexpected data revision or incomplete NOAA GeoTIFF")
        self._native = lru_cache(maxsize=2)(self._load_ice)

    def _load_ice(self, age):
        if age == 0:
            return self.present
        path = ROOT / ice_name(age)
        data = ice_grid(path)
        self.hashes[path.name] = digest(path)
        return data

    def time_sources(self, age):
        climate_age, _ = analogue_dates(age)
        info = dict(climate_years=bracket(climate_age, sorted(self.climate.series["bio1"][2]))[:2])
        if age <= DIRECT_END:
            dates = self.regional.thickness.dates if self.ice_source == "beyer" else AGES
            info["ice_years"] = bracket(age, dates)[:2]
        else:
            eas, nam, global_ice = self.regional.analogues.dates_for(age)
            temp, east, west, fall = drivers(age)
            info["analogue"] = dict(climate_bp=climate_age, eurasian_ice_bp=eas,
                                    north_american_ice_bp=nam, other_ice_bp=global_ice,
                                    northern_temperature_anomaly_c=temp, eurasian_m_sle=east,
                                    north_american_m_sle=west, model_sea_level_fall_m=fall)
        return info

    def geography(self, age):
        """Signed elevation with grounded ice, total ice extent and ice height."""
        if type(age) is not int or not 0 <= age <= MAX_YEAR:
            raise ValueError(f"Age must be an integer from 0 to {MAX_YEAR} years BP")
        if self.ice_source == "beyer":
            z, cap, ice_height = self.regional.terrain(self.bed, age)
        else:
            a, b, t = bracket(age, AGES)
            z, cap, ice_height = pmip_terrain(self.bed, self.present, self._native(a),
                                               self._native(b) if a != b else None, t)
        fixed = self.enclosed & ~cap
        z[fixed] = self.bed[fixed]
        # Preserve the generator's positive-land convention for dry basins.
        z[fixed & self.project_land] = 1.
        return z, cap, ice_height

    def at(self, age):
        z, cap, ice_height = self.geography(age)
        land = z > 0
        temp, rain, observed = self.climate.at(analogue_dates(age)[0])
        modern_ice = (self.regional.modern if self.ice_source == "beyer" else
                      resize(self.present[3].astype(np.uint8), self.width, True).astype(bool))
        return dict(elevation_m=z, ice=cap, ice_surface_m=ice_height, land=land,
                    floating_ice=cap & ~land, new_land=land & ~self.modern_land & ~cap,
                    common_land=land & self.modern_land & ~cap,
                    satellite_support=land & self.modern_land & self.project_land & ~cap & ~modern_ice,
                    temperature_c=temp, precipitation_mm_year=rain,
                    climate_support=observed)
