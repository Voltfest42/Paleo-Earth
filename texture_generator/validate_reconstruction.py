"""Blind PaleoDEM checks against both a geographic blend and unadjusted rotations."""
import argparse
import json

import cv2
import numpy as np

from frames import parse_age
from plate_model import Model, OUTPUT, xyz
from reference_data import HERE
from reconstruct import ANCHORS, Reconstruction, area_fraction, terrain


def coast(land):
    """Land-side cells adjacent to water. Wrap longitude only."""
    edge = (land != np.roll(land, 1, axis=1)) | (land != np.roll(land, -1, axis=1))
    edge[:-1] |= land[:-1] != land[1:]
    edge[1:] |= land[:-1] != land[1:]
    y, x = np.where(land & edge)
    if not len(x):
        raise ValueError("No land-water boundary")
    scale = 360 / land.shape[1]
    return xyz(np.column_stack(((x+.5)*scale-180, 90-(y+.5)*scale))).astype(np.float32)


def nearest_km(a, b):
    # Exact nearest neighbours on the unit sphere, converting chord to arc.
    # FLANN_INDEX_KDTREE_SINGLE avoids the randomised forest's run-to-run variance.
    tree = cv2.flann_Index(b, dict(algorithm=4))
    _, squared = tree.knnSearch(a, 1, params=dict(checks=-1))
    return 12742 * np.arcsin(np.minimum(1, np.sqrt(squared.ravel())*.5))


def scores(estimate, truth):
    land, reference = estimate > 0, truth > 0
    a, b = coast(land), coast(reference)
    distances = np.concatenate([nearest_km(a, b), nearest_km(b, a)])
    weights = np.sin((np.arange(len(truth))+.5)*np.pi/len(truth))
    mae = np.average(np.abs(estimate-truth).mean(axis=1), weights=weights)
    return dict(land_water_error_pct=round(area_fraction(land != reference)*100, 4),
                elevation_mae_m=round(float(mae), 2),
                coast_mean_km=round(float(distances.mean()), 2),
                coast_p95_km=round(float(np.percentile(distances, 95)), 2))


def evaluate(model, age):
    r = Reconstruction.at(model, age, validation=True)
    a, b = map(terrain, r.ages)
    estimates = dict(geographic=r.mix(a, b), rotations=r.interpolate(a, b),
                     adjusted=r.fit(a, b).interpolate(a, b))
    # Do not let the withheld terrain influence model fitting or interpolation.
    truth = terrain(age)
    row = dict(ma=age, anchors=r.ages, coverage=r.coverage(truth > 0))
    for label, estimate in estimates.items():
        row[label] = scores(estimate, truth)
    image = np.zeros((*truth.shape, 3), np.uint8)
    land = estimates["adjusted"] > 0
    image[:] = (19, 32, 54)
    image[land] = (109, 133, 129)
    image[land & (truth <= 0)] = (255, 155, 74)
    image[~land & (truth > 0)] = (61, 211, 255)
    output = OUTPUT / "validation"
    output.mkdir(exist_ok=True, parents=True)
    if not cv2.imwrite(str(output/f"{age}Ma.png"), image[:, :, ::-1]):
        raise OSError("Could not save error map")
    return row


def write_review(report):
    template = (HERE / "validation.template.html").read_text(encoding="utf-8")
    rows = json.loads(report.read_text())["results"]
    report.with_name("index.html").write_text(
        template.replace("__RESULTS__", json.dumps(rows)), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ages", type=parse_age, choices=ANCHORS[1:-1], nargs="+",
                        default=[5, 65, 100, 125, 200, 250, 300, 400, 500, 535])
    args = parser.parse_args()
    cv2.setNumThreads(3)
    model = Model.installed()
    rows = []
    for age in args.ages:
        rows.append(evaluate(model, age))
        print(age, rows[-1]["geographic"], rows[-1]["adjusted"], flush=True)
    report = OUTPUT / "validation/report.json"
    report.write_text(json.dumps(dict(**model.provenance(), results=rows), indent=2)+"\n")
    write_review(report)
    print(report)
