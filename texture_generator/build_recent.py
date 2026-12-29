"""Validate and review Holocene and Pleistocene inputs without installing textures."""
import argparse
import base64
import html
import json

import cv2
import numpy as np

from recent import Reconstruction, HERE, AGES, MAX_YEAR, resize, sea_level
from recent_schedule import recent_years

OUT = HERE / "output" / "recent"


def validate(age, data, width):
    for name, a in data.items():
        w = 720 if name in ("temperature_c", "precipitation_mm_year", "climate_support") else width
        if a.shape != (w//2, w) or not np.isfinite(a).all():
            raise ValueError(f"{age}: invalid {name}")
    land, ice = data["land"], data["ice"]
    if (not np.array_equal(data["elevation_m"] > 0, land)
            or not np.array_equal(data["floating_ice"], ice & ~land)
            or not np.array_equal(data["ice_surface_m"] > 0, ice)
            or np.any(data["satellite_support"] & ~data["common_land"])
            or np.any(data["new_land"] & data["common_land"])
            or not np.array_equal(data["new_land"] | data["common_land"], land & ~ice)
            or (not age and data["new_land"].any())):
        raise ValueError(f"Conflicting material masks at {age}")
    temp, rain = data["temperature_c"], data["precipitation_mm_year"]
    if not (-110 < temp.min() < 0 < temp.max() < 70 and 0 <= rain.min() < rain.max() < 25000):
        raise ValueError(f"Invalid annual climate at {age}")


def measure(age, data):
    h,w = data["ice"].shape
    edges = np.sin(np.linspace(np.pi/2, -np.pi/2, h+1))
    row_area = -np.diff(edges) * 2*np.pi*6371.0088**2 / w
    stats = {"years_bp": age, "global_curve_m": round(sea_level(age), 3)}
    for mask in ("ice", "floating_ice", "new_land"):
        stats[mask + "_km2"] = round(float(data[mask].sum(axis=1) @ row_area))
    # Check the North Sea shelf separately from the ice margin that crosses it.
    for name, x,y, key in [("beringia", -169, 65.7, "new_land"),
                           ("dogger", 2.5, 55, "land"),
                           ("north_sea_ice_free", 4.2, 54.8, "new_land"),
                           ("sunda", 108, -3, "new_land"),
                           ("canada", -82, 54, "ice"),
                           ("sweden", 15, 60, "ice")]:
        i,j = int((90-y)*w/360), int((x+180)*w/360)
        r = max(1, round(w/540))
        stats[name] = round(float(data[key][i-r:i+r+1,j-r:j+r+1].mean()), 3)
    return stats


def encode(rgb):
    ok, raw = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR),
                           [cv2.IMWRITE_PNG_COMPRESSION, 5])
    if not ok:
        raise ValueError("Could not encode diagnostic map")
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def diagnostic(data):
    w = min(1440, data["land"].shape[1])
    colors = np.array([[14,38,61],[89,147,122],[245,181,86],[235,246,255],[125,198,231]],np.uint8)
    labels = data["land"].astype(np.uint8)
    labels[data["new_land"]] = 2
    labels[data["ice"]] = 3
    labels[data["floating_ice"]] = 4
    result = [encode(colors[resize(labels, w, True)])]
    for key, stops, palette in (
        ("temperature_c", [-30,-10,0,10,20,30,40],
         [[82,57,139],[56,115,188],[137,209,230],[227,232,186],[255,206,113],[232,116,60],[154,53,51]]),
        ("precipitation_mm_year", [0,250,500,1000,2000,4000],
         [[201,134,73],[240,185,101],[208,220,150],[73,174,151],[42,112,166],[86,69,159]])):
        a = data[key]
        rgb = np.stack([np.interp(a, stops, c) for c in zip(*palette)],axis=2).astype(np.uint8)
        supported = data["climate_support"] & (resize(labels,720,True) > 0)
        rgb[~supported] = [14,38,61]
        rgb[~supported & (resize(labels,720,True) > 0)] = [81,94,106]
        result.append(encode(rgb))
    return result


def build(ages, width, *, paleo_dem=False, ice_source="beyer", save=()):
    limit = AGES[-1] if ice_source == "pmip" else MAX_YEAR
    if ages == [] or any(type(a) is not int or a < 0 or a > limit for a in [*(ages or ()), *save]):
        raise ValueError(f"Choose ages from 0 to {limit:,} years BP")
    out = OUT / (("paleodem-" if paleo_dem else "etopo-") + ice_source) / str(width)
    run = Reconstruction(width, paleo_dem=paleo_dem, ice_source=ice_source)
    if ages is None:
        ages = AGES if ice_source == "pmip" else recent_years()
    ages = sorted(set(ages).union(save))
    out.mkdir(parents=True, exist_ok=True)
    stats, maps = [], []
    for age in ages:
        data = run.at(age)
        validate(age, data, width)
        row = measure(age, data)
        row.update(run.time_sources(age))
        stats.append(row)
        maps.append({"stats": row, "layers": diagnostic(data)})
        if age in save:
            dest = out / f"{age:05d}bp.npz"
            tmp = dest.with_suffix(".tmp.npz")
            np.savez_compressed(tmp, years_bp=age, **data)
            tmp.replace(dest)
        print(f"{age:5d} BP    {row['ice_km2']/1e6:5.2f} M km2 ice    "
              f"{row['new_land_km2']/1e6:5.2f} M km2 exposed", flush=True)
        del data
    by_age = {row["years_bp"]:row for row in stats}
    if {0, 21000} <= by_age.keys():
        now, lgm = by_age[0], by_age[21000]
        for name in ("beringia", "dogger", "north_sea_ice_free", "sunda", "canada", "sweden"):
            if not (lgm[name] > .5 and lgm[name] > now[name]):
                raise ValueError(f"Inspect the modern and 21 ka {name} windows: {now[name]}, {lgm[name]}")
        if lgm["ice_km2"] <= now["ice_km2"]:
            raise ValueError("No glacial expansion")
    record = dict(width=width, years_bp=stats, sources=run.sources, sha256=run.hashes,
                  orientation="north up; cell centres; longitude -180 to 180; climate 720 x 360",
                  exported=sorted(save))
    (out / "validation.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    if maps:
        template = (HERE / "recent.template.html").read_text(encoding="utf-8")
        page = template.replace("__MAPS__", json.dumps(maps)).replace("__SOURCES__", html.escape(" · ".join(run.sources.values())))
        (out / "review.html").write_text(page, encoding="utf-8")
    print("Validated", len(stats), "dates in", out)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=2048)
    parser.add_argument("--ages", type=int, nargs="+", help="Integer years before present")
    parser.add_argument("--save", type=int, nargs="+", default=[], help="Also write these ages as .npz")
    parser.add_argument("--paleo-dem", action="store_true", help="Test with the coarse project bedrock")
    parser.add_argument("--pmip", action="store_true", help="Require PMIP4 10-minute ICE-6G_C grids")
    args = parser.parse_args()
    build(args.ages, args.width,
          paleo_dem=args.paleo_dem, ice_source="pmip" if args.pmip else "beyer", save=args.save)
