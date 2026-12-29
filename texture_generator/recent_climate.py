"""Annual Quaternary map fields on a half-degree, cell-centred grid."""
import numpy as np
import cv2

import earth
import lgm
import recent
from reference_data import digest

WIDTH = recent.CLIMATE_WIDTH


def land_field(left, right, t, background, ice):
    """Keep dated land cells, with a narrow transition into unsupported areas."""
    # Do not let a missing endpoint contaminate its valid neighbour. An
    # exposed shelf can be terrestrial in only one of the source grids.
    a = np.isfinite(left).astype(np.float32) * (1-t)
    b = np.isfinite(right).astype(np.float32) * t
    weighted = a*np.nan_to_num(left) + b*np.nan_to_num(right)
    weight = a+b
    # Carry coastal values to adjacent sub-grid islands. Divide by the
    # filtered coverage to exclude missing cells from the average.
    support = earth.blur(weight, .85)
    nearby = earth.blur(weighted, .85) / np.maximum(support, 1e-6)
    extra = (1-weight) * earth.smooth(.06, .55, support)
    land = weighted + extra*nearby + (1-weight-extra)*background
    return land + ice*(background-land)


def global_weight(climate_bp):
    """Approximate glacial intensity for cells without dated climate grids."""
    return float(np.clip(recent.sea_level(climate_bp) / recent.sea_level(21000), 0, 1))


class MapClimate:
    def __init__(self):
        self.climate = recent.Climate()
        self.dates = sorted(self.climate.series["bio1"][2])
        if self.dates != sorted(self.climate.series["bio12"][2]):
            raise ValueError("Temperature and precipitation dates do not align")
        # These are the same global endpoints as the main map series.
        temp, rain, _ = self.climate.baseline
        self.today = {"temperature": earth.sample(temp, WIDTH, 0, WIDTH//2, nodes=True),
                      "rainfall": earth.sample(rain / earth.DAYS.sum(), WIDTH, 0, WIDTH//2)}
        self.glacial = {name: pair[0] for name, pair in lgm.fields().items()}
        self.thickness = recent.Thickness()
        self.analogues = recent.IceAnalogues(self.thickness)
        self.present = self.thickness.at(0)
        self.growth = np.maximum(500., self.thickness.at(21000) - self.present)
        paths = [*self.climate.files, recent.SEA, recent.SEA_EXTENSION, recent.SEA_STACK,
                 recent.VOLUMES, recent.ROOT / recent.THICK]
        self.shared_hashes = {path.name: digest(path) for path in paths}
        endpoints = [lgm.TEMP_GRID, lgm.RAIN_GRID] if lgm.has_climate() else [lgm.ESTIMATES]
        self.hashes = {**self.shared_hashes, **{path.name: digest(path) for path in endpoints}}

    def fields(self, age, ice_mask):
        climate_bp = recent.analogue_dates(age)[0]
        a, b, t = recent.bracket(climate_bp, self.dates)
        fraction = global_weight(climate_bp)
        ice = earth.resize(ice_mask.astype(np.float32), WIDTH, cv2.INTER_AREA) / 255
        ice = earth.blur(ice, .65)
        # For ice-covered land, allow regional growth to be ahead of the
        # global proxy. A 500 m denominator floor suppresses thin-margin noise.
        height = self.analogues.combine(self.thickness.at, self.analogues.dates_for(age))
        growth = recent.resize(np.clip((height-self.present) / self.growth, 0, 1), WIDTH)
        strength = fraction + ice * np.maximum(0., growth-fraction)
        fields, ranges = {}, {}
        for mode, code, units in (("temperature", "bio1", 1.), ("rainfall", "bio12", earth.DAYS.sum())):
            left = self.climate.read(code, a) / units
            right = self.climate.read(code, b) / units
            now = self.today[mode]
            change = self.glacial[mode] - now
            ocean = now + fraction * change
            land = land_field(left, right, t, now + strength * change, ice)
            if not np.isfinite(land).all() or not np.isfinite(ocean).all():
                raise ValueError(f"Incomplete {mode} at {age} BP")
            low, high = min(land.min(), ocean.min()), max(land.max(), ocean.max())
            if not ((-110 < low < 0 < high < 70) if mode == "temperature" else (0 <= low < high < 100)):
                raise ValueError(f"Check {mode} units at {age} BP")
            fields[mode] = (land, ocean)
            ranges[mode] = [float(low), float(high)]
        return fields, dict(climate_bp=climate_bp, climate_years=[a,b], ranges=ranges,
                            global_glacial_fraction=fraction, sha256=self.hashes)
