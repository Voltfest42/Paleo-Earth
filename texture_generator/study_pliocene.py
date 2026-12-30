"""Evaluate alternate Last 6 Ma date lists against fixed-terrain 1K trials."""
from itertools import combinations

import cv2
import numpy as np

from build_pliocene import OUTPUT, TERRAIN
import earth
import generate
import paleoland

TRIALS = (2600, 2700, 2800, 3000, 3200, 3300, 3310, 3400, 3600, 3800, 4000, 4200, 4500, 4750)
WIDTH = 1024


def reference(age):
    """Test modest climate changes beyond 5 Ma without shifting any land."""
    directory = OUTPUT / "study" / f"{age}ka"
    dem = earth.resize(earth.load_dem(generate.MASTER_WIDTH, paleoland.paths(TERRAIN)[0]),
                       WIDTH, cv2.INTER_AREA)

    def prepare(size, options):
        import climate_maps
        a, b = climate_maps.fields(5), climate_maps.fields(10)
        w = (age - 5000) / 5000
        fields = [cv2.addWeighted(a[m][0], 1-w, b[m][0], w, 0) for m in ("temperature", "rainfall")]
        return paleoland.prepare_fields(TERRAIN, size, options, dem, *fields, paleoland.ice_margin(TERRAIN))

    generate.bake(directory, WIDTH, generate.read_settings(), {}, frame=None, provider=prepare)
    return directory


def best_dates(dates, errors, count):
    """Nearest date with ties going older. Always include the existing 5 Ma reference."""
    best = None
    for chosen in combinations(range(len(dates)-1), count):
        indexes = np.array([*chosen, len(dates)-1])
        selected = dates[indexes]
        if selected[0] > 2700 or np.diff(selected).max() > 500:
            continue
        distances = np.abs(dates[:-1, None] - selected)
        nearest = indexes[::-1][distances[:, ::-1].argmin(axis=1)]
        score = errors[np.arange(len(nearest)), nearest].mean()
        if best is None or score < best[0]:
            best = score, selected
    return best


def main():
    cv2.setNumThreads(2)
    folders = {ka: OUTPUT / str(WIDTH) / f"{ka}000bp" for ka in TRIALS}
    for path in folders.values():
        if not (path / "bake.json").exists():
            args = " ".join(str(k*1000) for k in TRIALS)
            raise SystemExit(f"First run build_pliocene.py --draft --years {args}")
    for ka in (5000, 5250, 5750):
        folders[ka] = reference(ka)
    use = None
    rgb = {}
    for ka, folder in folders.items():
        def read(name):
            return cv2.imread(str(folder / (name + ".png")), cv2.IMREAD_UNCHANGED)
        land = (read("masks/land") > 0) & (read("masks/ice") < 128)
        if use is not None and not np.array_equal(use, land):
            raise ValueError(f"Different land or ice masks at {ka} ka")
        use = land
        rgb[ka] = read("masters/diffuse")[land].astype(np.float32) / 257
    weights = np.cos(np.deg2rad(90 - (np.nonzero(use)[0]+.5)*360/WIDTH))
    dates = np.array([*TRIALS, 5000])
    errors = np.array([[np.average(np.abs(rgb[a]-rgb[b]).mean(axis=1), weights=weights)
                        for b in dates] for a in TRIALS])
    print("New dates | mean absolute colour difference (0–255) | dates in ka including 5 Ma")
    for count in range(5, len(TRIALS)+1):
        error, selected = best_dates(dates, errors, count)
        print(f"{count:>2} | {error:.2f} | {selected.tolist()}")
    print("Percentage of ice-free land with a change above 10 in any colour channel")
    for a, b in [(2700, 2800), (3200, 3310), (3300, 3310), (5000, 5250), (5000, 5750)]:
        change = np.abs(rgb[a]-rgb[b]).max(axis=1)
        print(f"{a} to {b} ka: {np.average(change > 10, weights=weights):.2%}")


if __name__ == "__main__":
    main()
