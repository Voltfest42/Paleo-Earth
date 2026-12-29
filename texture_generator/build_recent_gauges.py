"""Rebuild the recent gauge samples from the map fields and Antarctic CO2."""
import json

import cv2
import numpy as np

from build_recent_maps import MASTER_WIDTH, check_inputs, read_mask, source
from recent_climate import MapClimate
from recent_schedule import map_years
from reference_data import HERE

DATA = HERE.parent / "data"
CO2 = HERE / "sources/recent/antarctica2015co2composite-noaa.txt"


def carbon_dioxide(path):
    """Sample Bereiter et al. (2015) in gas years BP, without extrapolating."""
    with path.open(encoding="utf-8-sig") as file:
        # Descriptive metadata above the column names can span unmarked lines.
        if not any(line.split()[:2] == ["age_gas_calBP", "co2_ppm"] for line in file):
            raise ValueError("Expected the NOAA Antarctic CO2 composite")
        ages, ppm = np.loadtxt(file, usecols=(0, 1), unpack=True)
    # Zero in the app means Today. The ice-core chronology uses 1950 as 0 BP.
    years = [1, 50, *range(100, 100001, 100), *range(101000, 800001, 1000)]
    if (not np.all(np.diff(ages) > 0) or not np.all(np.isfinite(ppm) & (ppm > 0))
            or ages[0] > years[0] or ages[-1] < years[-1]):
        raise ValueError("Invalid ice-core chronology or CO2 values")
    values = np.interp(years, ages, ppm)
    return [[year, round(float(value), 1)] for year, value in zip(years, values)]


def global_mean(land, ocean, mask):
    """Blend temperatures in °C by land coverage, then weight by cell area."""
    rows, cols = land.shape
    coverage = cv2.resize(mask, (cols, rows), interpolation=cv2.INTER_AREA) / 255.
    latitudes = 90 - (np.arange(rows) + .5) * 180 / rows
    zonal = (ocean + coverage * (land - ocean)).mean(axis=1)
    return float(np.average(zonal, weights=np.cos(np.deg2rad(latitudes))))


def temperatures(climate):
    run = MapClimate()
    means = {}
    for year in map_years()["temperature"]:
        directory, report = source(year)
        check_inputs(report, run.shared_hashes)
        fields, _ = run.fields(year, read_mask(directory, "ice", MASTER_WIDTH))
        land = read_mask(directory, "land", MASTER_WIDTH)
        means[year] = global_mean(*fields["temperature"], land)
    # Use the changes in the map series on the gauge's existing Today/LGM scale.
    today, lgm = climate["0"]["tempC"], climate["0.021"]["tempC"]
    scale = (today - lgm) / (means[0] - means[21000])
    return [[year, round(today + scale * (mean - means[0]), 2)]
            for year, mean in means.items()]


if __name__ == "__main__":
    cv2.setNumThreads(1)
    anchors = json.loads((DATA / "climate.json").read_bytes())
    series = {"co2Ppm": carbon_dioxide(CO2), "tempC": temperatures(anchors)}
    # Keep one sample per line for readable changes when source data changes.
    out = DATA / "recent-gauges.json"
    groups = [f'  "{key}": [\n' + ",\n".join("    " + json.dumps(pair, allow_nan=False)
                                              for pair in pairs) + "\n  ]"
              for key, pairs in series.items()]
    out.write_text("{\n" + ",\n".join(groups) + "\n}\n", encoding="utf-8")
    print(f"Saved {out} with {len(series['co2Ppm'])} CO2 and {len(series['tempC'])} temperature samples")
