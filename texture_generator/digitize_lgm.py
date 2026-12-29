"""Recover coarse annual estimates from Kageyama et al. (2021), figs 2b and 6a.

Climate of the Past 17, 1065-1089, doi:10.5194/cp-17-1065-2021 (CC BY 4.0).
Use full pages 8 and 12 of the publisher PDF rasterized at 1164 x 1536.
Only derived scalar fields are shipped. Do not treat them as model output.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np


def field(path, extent, legend, values):
    page = cv2.imread(str(path))
    if page is None or page.shape[:2] != (1536, 1164):
        raise ValueError(f"Expected a 1164 x 1536 page at {path}")
    x, y, w, h = extent
    chart = page[y:y+h, x:x+w].astype(np.float32)
    col, rows = legend
    palette = np.array([np.median(page[r-1:r+2, col-2:col+3], axis=(0, 1)) for r in rows])
    # Discard coast ink, frame and stippling. Estimate the field on a coarser
    # grid by normalized convolution of the remaining colour-bin midpoints.
    d2 = ((chart[:, :, None] - palette) ** 2).sum(axis=-1)
    weights = np.exp(-d2.min(axis=-1) / 850)
    weights[:2] = weights[-2:] = 0
    weights[:, :2] = weights[:, -2:] = 0
    samples = np.asarray(values)[d2.argmin(axis=-1)]
    if min(values) >= 0:
        # A dense black coastline in the Canadian Arctic can resemble the
        # darkest wet bin in luminance. All wet bins are strongly chromatic.
        weights[(samples >= 5) & (chart[:, :, 1] - chart[:, :, 2] < 42)] = 0
    # The panels start at Greenwich, with the poles at the upper/lower edges.
    def reduce(a):
        b = cv2.GaussianBlur(np.pad(a, ((0, 0), (12, 12)), mode="wrap"),
                             (0, 0), 1.7, borderType=cv2.BORDER_REPLICATE)[:, 12:-12]
        return np.roll(cv2.resize(b, (144, 72), interpolation=cv2.INTER_AREA), 72, axis=1)
    if np.min(reduce(weights)) < 1e-5:
        raise ValueError("Check page crop and legend registration")
    return (reduce(samples * weights) / reduce(weights)).round(2).astype(np.float32)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page8", type=Path)
    parser.add_argument("page12", type=Path)
    args = parser.parse_args()
    anomaly = field(args.page8, (97, 383, 395, 197),
                    (508, np.rint(388 + (np.arange(20) + .5) * 8.9).astype(int)),
                    -np.arange(20) - .5)
    rain = field(args.page12, (193, 142, 332, 166),
                 (539, [291, 266, 241, 216, 191, 166, 151]),
                 [.75, 2.25, 3.75, 5.25, 6.75, 8.25, 9.75])
    np.savez_compressed(Path(__file__).with_name("lgm_estimates.npz"),
                        anomaly=anomaly, rain=rain)
