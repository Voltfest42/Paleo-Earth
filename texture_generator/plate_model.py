"""Use GPlates' native reconstruction tree and PALEOMAP feature validity rules."""
from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import cv2
import numpy as np

from reference_data import HERE, digest

MODEL = Path("GeoData/FeatureCollections/AltPlateReconstructions/Scotese_PALEOMAP_GlobalPlateModel")
ROT = "PALEOMAP_PlateModel.rot"
TERRANES = "PALEOMAP_TerranePolygons.gpmlz"
BORDERS = "PALEOMAP_PoliticalBoundaries.gpmlz"
OUTPUT = HERE / "output/reconstructions"


def xyz(lonlat):
    lon, lat = np.deg2rad(lonlat).T
    return np.column_stack((np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)))


def lonlat(vectors):
    x, y, z = vectors.T
    return np.rad2deg(np.column_stack((np.arctan2(y, x), np.arctan2(z, np.hypot(x, y)))))


def axes_gpml(ids):
    # Reconstruct the three Cartesian basis vectors on each plate in one call.
    # This avoids hundreds of application launches and leaves interpolation,
    # plate circuits and parent changes entirely to GPlates.
    start = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<gpml:FeatureCollection xmlns:gpml="http://www.gplates.org/gplates" '
             'xmlns:gml="http://www.opengis.net/gml" gpml:version="1.6.0339">')
    return start + ''.join(f"""
<gml:featureMember><gpml:UnclassifiedFeature>
<gpml:reconstructionPlateId><gpml:ConstantValue><gpml:value>{pid}</gpml:value>
<gpml:valueType>gpml:plateId</gpml:valueType></gpml:ConstantValue></gpml:reconstructionPlateId>
<gpml:unclassifiedGeometry><gpml:ConstantValue><gpml:value>
<gml:LineString><gml:posList gml:dimension="2">0 0 0 90 90 0</gml:posList></gml:LineString>
</gpml:value><gpml:valueType>gml:LineString</gpml:valueType></gpml:ConstantValue></gpml:unclassifiedGeometry>
</gpml:UnclassifiedFeature></gml:featureMember>""" for pid in ids) + '</gpml:FeatureCollection>'


def segments(path):
    """Read GPlates GMT output, keeping each feature part separate."""
    plate, points = None, []
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if line.startswith(">"):
                if points:
                    yield plate, np.asarray(points)
                    plate, points = None, []
                if line.startswith("> reconstructionPlateId "):
                    plate = int(line.split()[2])
            elif line.strip():
                x, y = map(float, line.split())
                if not (-180 <= x <= 180 and -90 <= y <= 90):
                    raise ValueError(f"Bad GPlates position in {path.name}")
                points.append((x, y))
    if points:
        yield plate, np.asarray(points)


@dataclass(frozen=True)
class Model:
    exe: Path
    directory: Path

    @classmethod
    def installed(cls):
        exe = os.getenv("GPLATES_EXE") or shutil.which("gplates")
        if not exe:
            root = Path(os.getenv("ProgramFiles", "C:/Program Files")) / "GPlates"
            exe = next(iter(sorted(root.glob("GPlates */gplates.exe"), reverse=True)), None)
        if not exe or not Path(exe).is_file():
            raise FileNotFoundError("Set GPLATES_EXE to the GPlates command-line executable")
        exe = Path(exe).resolve()
        folder = Path(os.getenv("PALEOMAP_MODEL", exe.parent / MODEL)).resolve()
        for filename in (ROT, TERRANES, BORDERS):
            if not (folder / filename).is_file():
                raise FileNotFoundError(f"Set PALEOMAP_MODEL to the folder containing {filename}")
        return cls(exe, folder)

    def run(self, cwd, *args):
        process = subprocess.run([self.exe, *args], cwd=cwd, timeout=120, capture_output=True,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if process.returncode:
            raise RuntimeError(f"GPlates failed ({process.returncode}): "
                               + (process.stdout + process.stderr).decode(errors="replace")[:800])
        return process.stdout.decode(errors="replace").strip()

    def provenance(self):
        return dict(gplates=self.run(HERE, "--version"), anchor=0,
                    model_sha256={f: digest(self.directory / f) for f in (ROT, TERRANES, BORDERS)})

    def reconstruct(self, age, filename, content=None):
        if not 0 <= age <= 540:
            raise ValueError("Age must be within the PaleoEarth timeline")
        OUTPUT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
            directory = Path(tmp)
            path = self.directory / filename
            if content is not None:
                path = directory / filename
                path.write_text(content, encoding="utf-8")
            self.run(directory, "reconstruct", "-r", self.directory / ROT, "-l", path,
                     "-a", "0", "-t", str(age), "-e", "gmt", "-o", "result")
            parts = list(segments(directory / "result.xy"))
            if not parts:
                raise ValueError(f"No {filename} geometries at {age} Ma")
            return parts

    @lru_cache(maxsize=12)
    def rotations(self, age):
        ids = sorted({int(m[1]) for m in re.finditer(r"^\s*(\d+)\s+", (self.directory / ROT)
                      .read_text("latin1"), re.M)} - {0, 999})
        result = {0: np.eye(3)}
        for pid, coords in self.reconstruct(age, "axes.gpml", axes_gpml(ids)):
            matrix = xyz(coords).T
            if (pid not in ids or pid in result or matrix.shape != (3, 3)
                    or not np.allclose(matrix.T @ matrix, np.eye(3), atol=1e-6)
                    or np.linalg.det(matrix) < .999999):
                raise ValueError(f"Invalid rotation for plate {pid} at {age} Ma")
            # Remove sub-microdegree rounding from the GMT text export.
            u, _, vt = np.linalg.svd(matrix)
            result[pid] = u @ vt
        if set(ids) != result.keys() - {0}:
            raise ValueError("Incomplete GPlates rotation export")
        return result

    def stage(self, source, target, plate):
        """Forward rotation for a known plate, from source Ma to target Ma."""
        return self.rotations(target)[plate] @ self.rotations(source)[plate].T


def paths(coords, width, polygon=False):
    """Project short spherical arcs. Repeat pieces at the seam and cap polar rings."""
    vectors = xyz(coords)
    divisions = np.ceil(np.linalg.norm(np.diff(vectors, axis=0), axis=1) * 360/np.pi)
    count = np.maximum(1, divisions.astype(int))
    if count.max() > 1:
        seg = np.repeat(np.arange(len(count)), count)
        start = np.cumsum(count) - count
        frac = ((np.arange(len(seg)) - start[seg]) / count[seg])[:, None]
        coords = lonlat(np.vstack([vectors[seg]*(1-frac) + vectors[seg+1]*frac, vectors[-1]]))
    lon = np.unwrap(coords[:, 0], period=360)
    lat = coords[:, 1]
    if polygon and abs(lon[-1] - lon[0]) > 180:
        pole = 90 if lat.mean() > 0 else -90
        lon = np.r_[lon, lon[-1], lon[0]]
        lat = np.r_[lat, pole, pole]
    points = np.column_stack((lon + 180, 90 - lat)) * (width / 360) - .5
    lo = int(np.ceil((-points[:, 0].max()-5) / width))
    hi = int(np.floor((width+5-points[:, 0].min()) / width))
    for shift in range(lo, hi+1):
        yield np.rint((points + (shift*width, 0))*16).astype(np.int32)


def partition(parts, width):
    """Rasterise valid terranes. Smaller blocks have priority within overlaps."""
    ids = np.full((width//2, width), -1, np.int16)
    overlap = np.zeros_like(ids, np.uint8)
    rings = []
    for pid, coords in parts:
        if len(coords) < 4 or not np.allclose(coords[0], coords[-1], atol=1e-5):
            # Two open continental boundary lines are in the polygon collection.
            continue
        if pid is None:
            raise ValueError("Terrane without a rotation ID")
        for ring in paths(coords, width, True):
            rings.append((cv2.contourArea(ring), pid, ring))
    for _, pid, ring in sorted(rings, key=lambda x: -x[0]):
        x0, y0 = np.maximum(0, ring.min(axis=0)//16 - 1)
        x1, y1 = np.minimum([width, width//2], ring.max(axis=0)//16 + 2)
        if x1 <= x0 or y1 <= y0:
            continue
        region = np.s_[y0:y1, x0:x1]
        mask = np.zeros(ids[region].shape, np.uint8)
        cv2.fillPoly(mask, [ring - np.int32([x0, y0])*16], 1, shift=4)
        current = ids[region]
        overlap[region] |= (current >= 0) & (current != pid) & (mask > 0)
        current[mask > 0] = pid
    if not (ids >= 0).any():
        raise ValueError("No closed PALEOMAP terranes found")
    return ids, overlap


def political_lines(parts, width):
    image = np.zeros((width//2, width), np.uint8)
    for plate, coords in parts:
        if plate is None:
            # Several fragments in this collection have no motion assignment.
            continue
        for line in paths(coords, width):
            cv2.polylines(image, [line], False, 255, max(1, round(5*width/8192)), cv2.LINE_AA, 4)
    return image
