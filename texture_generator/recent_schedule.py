"""Quaternary and Pliocene dates. Print the reproducible manifest with this script."""
import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / "data/recent-frames.json"
DIRECT_END = 120_000
MAX_YEAR = 2_580_000
PLIOCENE_BP = [2600000, 2700000, 2800000, 3000000, 3200000, 3300000,
               3310000, 3400000, 3800000, 4000000, 4200000, 4500000]


def pliocene_years(path=MANIFEST):
    """Only Last 6 Ma uses these climate snapshots on the 5 Ma terrain."""
    dates = json.loads(path.read_bytes())["plioceneBP"]
    if not dates or any(type(y) is not int or y % 10000 or not MAX_YEAR < y < 5000000
                        or (i and y <= dates[i-1]) for i, y in enumerate(dates)):
        raise ValueError("Invalid Pliocene surface dates")
    return dates


def recent_years(path=MANIFEST):
    """Validate the shared site manifest without importing the rendering stack."""
    data = json.loads(path.read_text(encoding="utf-8"))
    years, coarse = data["yearsBP"], data["coarseBP"]
    for seq in (years, coarse):
        if (not seq or any(type(y) is not int for y in seq) or sorted(set(seq)) != seq
                or seq[0] != 0 or seq[-1] != MAX_YEAR):
            raise ValueError("Invalid recent surface dates")
    required = {*range(0, 32000, 1000), *range(32000, DIRECT_END+1, 2000),
                *range(DIRECT_END, 500001, 10000)}
    if (not required.issubset(years) or not set(coarse).issubset(years)
            or not {21000, 100000, DIRECT_END, 500000}.issubset(coarse)
            or any(y != 21000 and y % 10000 for y in coarse)
            or any(b-a > 50000 for a, b in zip(coarse, coarse[1:]))
            or any(y > 500000 and y not in coarse for y in years)):
        raise ValueError("Incomplete or unreachable Pleistocene surface dates")
    return years


def map_years(path=MANIFEST):
    """Map snapshots use the existing surface IDs, masks and outlines."""
    data = json.loads(path.read_text(encoding="utf-8"))
    surface = set(recent_years(path))
    coarse = set(data["coarseBP"])
    result = {}
    for mode in ("topography", "temperature", "rainfall"):
        dates = data["topographyBP" if mode == "topography" else "climateBP"]
        if (any(type(y) is not int for y in dates) or sorted(set(dates)) != dates
                or not coarse.issubset(dates) or not surface.issuperset(dates)
                or any(y > DIRECT_END and y not in dates for y in surface)):
            raise ValueError(f"Invalid recent {mode} dates")
        result[mode] = dates
    return result


def schedule(native):
    """Select additional frames on 10 ka ticks with a few half-step exceptions."""
    import numpy as np
    from recent import sea_curve, volume_series

    volume = volume_series()
    sea = np.interp(volume[:, 0]*1000, *sea_curve())
    # Compare nearest-frame reconstructions with every intervening 1 ka sample.
    # Temperature is given a visual weight of 3 m per degree in the distance.
    signals = np.column_stack((sea, volume[:, 2:4], 3*volume[:, 1]))

    def select(start, stop, limit):
        best = {start: (0, [])}
        for end in range(start+10, stop+1, 10):
            candidates = []
            for prev in range(max(start, end-limit), end, 10):
                ticks = np.arange(prev, end)
                nearest = np.where(ticks*2 < prev+end, prev, end)
                error = np.sum((signals[ticks]-signals[nearest])**2)
                # The per-frame cost controls download density on the 5 Ma view.
                cost, dates = best[prev]
                candidates.append((cost+error+15000, [*dates, end]))
            best[end] = min(candidates)
        return best[stop][1]

    mid = list(range(130, 501, 10))
    mid.extend(t+5 for t in range(120, 500, 10) if abs(sea[t+10]-sea[t]) > 50)
    far = select(500, 1000, 50) + select(1000, 2000, 50) + select(2000, MAX_YEAR//1000, 50)
    # Keep the Last Glacial Maximum instead of the 20 ka tick.
    coarse = [0, 10, 21, *range(30, 121, 10), *select(120, 500, 40), *far]
    older = [t*1000 for t in sorted(mid)+far]
    # Keep half-millennium terrain steps when sea level changed by at
    # least five metres over the enclosing millennium. Climate has no
    # sub-millennial grids. All three views share the older analogues.
    terrain = [t for t in native if t % 1000 == 0 or
               (t % 1000 == 500 and abs(sea[t//1000+1]-sea[t//1000]) >= 5)]
    climate = [*range(0, 22000, 1000), *range(22000, DIRECT_END+1, 2000)]
    return {"plioceneBP": PLIOCENE_BP, "yearsBP": [*native, *older], "coarseBP": [t*1000 for t in coarse],
            "topographyBP": terrain+older, "climateBP": climate+older}


if __name__ == "__main__":
    from recent import Thickness

    print(json.dumps(schedule(Thickness().dates)))
