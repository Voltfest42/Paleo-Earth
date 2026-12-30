"""Reconstruct a target from the two surrounding PaleoDEMs in plate coordinates."""
from dataclasses import dataclass

import cv2
import numpy as np

import earth
from frames import FRAMES, frame_id
from plate_model import TERRANES, partition
from reference_data import WORK
import topography

ANCHORS = tuple(a for a, row in FRAMES.items() if row["source"] == "paleodem" and not row.get("exactOnly"))
NATIVE = 3600


def bracket(age, *, validation=False):
    if not np.isfinite(age) or not ANCHORS[0] < age < ANCHORS[-1]:
        raise ValueError("Choose an age strictly between the youngest and oldest PaleoDEMs")
    if validation != (age in ANCHORS):
        raise ValueError("Validation needs an existing PaleoDEM. For a new frame choose an intermediate age.")
    return max(a for a in ANCHORS if a < age), min(a for a in ANCHORS if a > age)


def dem_path(age):
    return WORK / f"paleodems/{frame_id(age)}_paleodem_{age}.nc"


def terrain(age):
    # The reviewed brushes are indexed on the 8K master. Resample those
    # repairs once before transporting their elevation to the new age.
    if age in (10, 15, 20, 25, 30) or (topography.HERE / f"overrides/{age}Ma/deep_ocean.png").exists():
        return earth.resize(topography.elevation(age), NATIVE, cv2.INTER_AREA)
    z = earth.load_dem(NATIVE, dem_path(age))
    topography.repair(z, age)
    return z


def area_fraction(mask, domain=None):
    weights = np.sin((np.arange(len(mask)) + .5) * np.pi/len(mask))
    cells = mask if domain is None else mask & domain
    total = weights.sum()*mask.shape[1] if domain is None else weights @ domain.sum(axis=1)
    if not total:
        raise ValueError("Empty geographic domain")
    return float(weights @ cells.sum(axis=1) / total)


def sphere(width):
    angle = (np.arange(width, dtype=np.float32) + .5)*(2*np.pi / width)
    lon, lat = angle - np.pi, np.pi/2 - angle[:width//2, None]
    return np.dstack((np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon),
                      np.broadcast_to(np.sin(lat), (width//2, width))))


def offset_field(ids, rotations):
    """Regularise the rotation fields at plate boundaries before applying them."""
    width = ids.shape[1]
    p = sphere(width)
    offset = np.zeros_like(p)
    # Reserve the final entry for unassigned (-1) cells. Interpolate the
    # operator, not neighbouring position vectors which diverge at the poles.
    operators = np.zeros((int(ids.max())+2, 3, 3), np.float32)
    for pid in np.unique(ids):
        if pid >= 0:
            operators[pid] = rotations[int(pid)] - np.eye(3)
    # Normalised convolution carries motion across narrow rifts. Where the
    # nearby polygons provide < 5% of the kernel, taper to a fixed geographic
    # sample. Work in Cartesian space to preserve continuity at 180°.
    sigma = max(1., width / 360 * .9)
    weight = earth.blur((ids >= 0).astype(np.float32), sigma)
    for row in range(3):
        coeffs = earth.blur(operators[ids, row], sigma)
        offset[..., row] = np.einsum("ijk,ijk->ij", coeffs, p)
    return offset / np.maximum(weight[:, :, None], .05)


def coordinates(offset, width):
    """Maps from target cell centres into the source frame, in source pixels."""
    delta = earth.sample(offset, width, 0, width//2)
    stationary = (delta[..., 0] == 0) & (delta[..., 1] == 0) & (delta[..., 2] == 0)
    v = sphere(width) + delta
    x, y, z = cv2.split(v)
    scale = width/(2*np.pi)
    u = np.arctan2(y, x)*scale + width/2 - .5
    v = width/4 - np.arctan2(z, np.hypot(x, y))*scale - .5
    # Preserve exact zero elevation at stationary coastlines.
    np.copyto(u, np.arange(width, dtype=np.float32), where=stationary)
    np.copyto(v, np.arange(width//2, dtype=np.float32)[:, None], where=stationary)
    return u, v.clip(0, width//2 - 1)


def warp(field, offset, *, categorical=False):
    if field.shape[0]*2 != field.shape[1]:
        raise ValueError("Expected a complete equirectangular field")
    return cv2.remap(field, *coordinates(offset, field.shape[1]),
                     cv2.INTER_NEAREST if categorical else cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_WRAP)


def agreement(a, b, width):
    """Local anchor mismatch, with a penalty for changing land into ocean."""
    residual = np.minimum(np.abs(a-b), 1800) + np.float32(600)*((a > 0) != (b > 0))
    # Compare broad regions, not individual islands or one-pixel ridges.
    coarse = earth.resize(residual, 720, cv2.INTER_AREA)
    return earth.resize(earth.blur(coarse, 5), width)


@dataclass
class Reconstruction:
    age: float
    ages: tuple
    ids: np.ndarray
    overlap: np.ndarray
    offsets: tuple

    @classmethod
    def at(cls, model, age, *, validation=False):
        ages = bracket(age, validation=validation)
        ids, overlap = partition(model.reconstruct(age, TERRANES), NATIVE//2)
        offsets = []
        active = set(np.unique(ids)) - {-1}
        for source in ages:
            # Inverse mapping avoids leaving holes between forward-projected samples.
            rotations = {pid: model.stage(age, source, pid) for pid in active}
            offsets.append(offset_field(ids, rotations))
        return cls(age, ages, ids, overlap, tuple(offsets))

    @property
    def fraction(self):
        a, b = self.ages
        return (self.age - a)/(b - a)

    def mix(self, a, b):
        return cv2.addWeighted(a, 1-self.fraction, b, self.fraction, 0)

    def interpolate(self, a, b):
        return self.mix(warp(a, self.offsets[0]), warp(b, self.offsets[1]))

    def fit(self, a, b):
        """Reduce model displacement where the anchors support less motion.

        Compare both sources at the same age. Adjust sample positions once,
        rather than cross-fading multiple copies of the same coastline.
        No data from a held-out target are used here.
        """
        def loss(factor):
            left, right = self.offsets
            return agreement(warp(a, factor*left), warp(b, factor*right), self.ids.shape[1])

        raw = agreement(a, b, self.ids.shape[1])
        full = loss(1.)
        half = loss(.5)
        # Prefer the geological model when the alternatives are ambiguous.
        scores = np.stack([raw + 14, half + 7, full])
        weights = np.exp(-(scores - scores.min(axis=0))/(12 + .075*scores.min(axis=0)))
        strength = (weights[2] + .5*weights[1]) / weights.sum(axis=0)
        strength = np.where(full <= np.minimum(raw, half), 1., strength)
        strength = earth.blur(strength.astype(np.float32), self.ids.shape[1]/360 * 1.2)
        return Reconstruction(self.age, self.ages, self.ids, self.overlap,
                              tuple(v*strength[..., None] for v in self.offsets))

    def coverage(self, land):
        mask = earth.resize(land.astype(np.uint8), self.ids.shape[1], cv2.INTER_NEAREST) > 0
        return dict(plates=len(set(np.unique(self.ids)) - {-1}),
                    covered_land=area_fraction(self.ids >= 0, mask),
                    overlapping_land=area_fraction(self.overlap > 0, mask),
                    covered_globe=area_fraction(self.ids >= 0))

    def fields(self):
        """Transport smooth scalar fields in physical units, never rendered colours."""
        import climate_maps
        anchors = [climate_maps.fields(a) for a in self.ages]
        fields = {}
        for mode in ("temperature", "rainfall"):
            cells = [earth.sample(anchor[mode][0], 720, 0, 360, nodes=anchor[mode][1])
                     for anchor in anchors]
            fields[mode] = self.interpolate(*cells)
        return fields
