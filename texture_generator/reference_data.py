"""Download or verify the 0 Ma reference data. No network access during a bake."""
import argparse
import hashlib
import shutil
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources"
WORK = HERE.parent / "working_files"
DEM = WORK / "paleodems/1_paleodem_0.nc"
TEMP = WORK / "climate_data_raw/Temperature, gmst_scotese02a_v21321_csv-grid/000_temp.csv"
ICE = "icec.mon.ltm.1991-2020.nc"
RAIN = "precip.mon.ltm.1991-2020.nc"
HEIGHT = "gebco_08_rev_elev_21600x10800.tif"
MONTHS = "january february march april may june july august september october november december".split()


def marble(month, width=5400):
    return f"blue_marble/world.2004{month:02d}.3x{width}x{width // 2}.jpg"


def urls():
    bm = "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/"
    psl = "https://psl.noaa.gov/thredds/fileServer/Datasets/"
    result = {HEIGHT: bm + "topography/" + HEIGHT, RAIN: psl + "gpcp/" + RAIN,
              ICE: psl + "noaa.oisst.v2.highres/" + ICE}
    for width, months in [(5400, range(1, 13)), (21600, [1, 8])]:
        for m in months:
            name = marble(m, width)
            result[name] = bm + f"bmng-base/{MONTHS[m - 1]}/" + Path(name).name
    return result


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify(download=False):
    expected = {name: h for h, name in (line.split() for line in
                (HERE / "sources.sha256").read_text().splitlines())}
    missing = []
    for name, url in urls().items():
        path = SOURCES / name
        if not path.exists() and download:
            print("Fetching", name, flush=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".part")
            with urllib.request.urlopen(url, timeout=120) as response, tmp.open("wb") as out:
                shutil.copyfileobj(response, out)
            if digest(tmp) != expected[name]:
                raise ValueError(f"Unexpected download for {name}. Check {url}")
            tmp.replace(path)
        if not path.is_file():
            missing.append(name)
        elif digest(path) != expected[name]:
            raise ValueError(f"Source differs from recorded version: {path}")
    if missing:
        raise FileNotFoundError(f"Missing {len(missing)} files. Run python reference_data.py --fetch")
    for path in [TEMP, DEM]:
        if not path.is_file():
            raise FileNotFoundError(f"Missing local PaleoEarth dataset: {path}")
    print("Verified 17 external files and found both project inputs.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing reference files")
    verify(parser.parse_args().fetch)
