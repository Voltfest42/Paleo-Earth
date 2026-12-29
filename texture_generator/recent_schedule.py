"""Pleistocene surface dates. Print the reproducible manifest with this script."""
import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / "data/recent-frames.json"
DIRECT_END = 120_000
MAX_YEAR = 2_580_000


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
    return {"yearsBP": [*native, *(t*1000 for t in sorted(mid)+far)],
            "coarseBP": [t*1000 for t in coarse]}


if __name__ == "__main__":
    from recent import Thickness

    print(json.dumps(schedule(Thickness().dates)))
