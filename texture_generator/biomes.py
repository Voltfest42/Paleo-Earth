"""Time-varying detail for prehistoric land albedo, independent of relief."""
import math

import cv2
import numpy as np

from earth import smooth
from materials import triplanar


def blend(a, b, weight):
    """Keep local contrast constant when mixing independent detail fields."""
    return (a * (1 - weight) + b * weight) / np.hypot(1 - weight, weight)


def value_noise(seed, age, km, duration, width=1024):
    """Four channels of smooth 4D value noise sampled at (x, y, z, time).

    Interpolate time on the lattice first, then evaluate the three spatial
    axes on the globe. Longitude wraps naturally and all meridians share
    each pole. No previous frame or render order enters the random seed.
    """
    radius = 6371 / km
    size = math.ceil(radius * 2) + 3
    time = age / duration
    tick = math.floor(time)

    def lattice(i):
        rng = np.random.default_rng([seed, km, i])
        return rng.standard_normal((size, size, size, 4), dtype=np.float32)

    grid = blend(lattice(tick), lattice(tick + 1), np.float32(smooth(0, 1, time - tick)))
    lon = (np.arange(width, dtype=np.float32) + .5) * (2 * np.pi / width) - np.pi
    lat = np.linspace(np.pi / 2, -np.pi / 2, width // 2 + 1, dtype=np.float32)[:, None]
    c = np.cos(lat)
    c[[0, -1]] = 0

    def axis(q):
        p = (q + 1) * radius
        i = np.floor(p).astype(np.int32)
        t = smooth(0, 1, p - i.astype(np.float32))[..., None]
        norm = np.hypot(1 - t, t)
        return ((i, (1 - t) / norm), (i + 1, t / norm))

    xs, ys, zs = axis(c * np.cos(lon)), axis(c * np.sin(lon)), axis(np.sin(lat))
    result = np.zeros((len(lat), width, 4), np.float32)
    for x, wx in xs:
        for y, wy in ys:
            for z, wz in zs:
                result += grid[x, y, z] * (wx * wy * wz)
    return result


class LandDetail:
    """Mix independently oriented satellite residuals with regional noise masks."""

    def __init__(self, seed, age, tiles):
        self.seed, self.age = seed, age
        self.tiles = tiles
        # Coarse provinces outlast dune patterns and individual stands of trees.
        self.regions = value_noise(seed, age, 430, 27)
        self.warp = value_noise(seed, age, 142, 10)

    def layer(self, xyz, name, phase, mask, scale):
        """Adjacent time intervals share an endpoint, including its orientation."""
        key, sources = self.tiles[name]
        index = math.floor(phase)

        def sample(i):
            rng = np.random.default_rng([self.seed, key, i])
            # A stable rotation in 3D avoids seams and singularities at the poles.
            basis, _ = np.linalg.qr(rng.standard_normal((3, 3)))
            basis[:, 0] *= np.linalg.det(basis)
            rotated = cv2.transform(xyz, basis.astype(np.float32))
            return triplanar(sources[i % len(sources)], *cv2.split(rotated),
                             scale * rng.uniform(.86, 1.14))

        t = phase - index
        # Shift the transition locally without moving its endpoints.
        w = smooth(0, 1, t + .92 * t * (1 - t) * np.tanh(mask))
        return blend(sample(index), sample(index + 1), w)

    def sample(self, above, start):
        """Evaluate just the land pixels, packed in rows for OpenCV remap."""
        width = above.shape[1]
        result = np.zeros((*above.shape, 5), np.float32)
        rows, cols = np.nonzero(above)
        count = len(cols)
        if not count:
            return cv2.split(result)

        def pack(values):
            return np.pad(values.astype(np.float32), (0, -count % 512)).reshape(-1, 512)

        u, v = (pack(cols) + .5) / width, (pack(rows) + start + .5) / width
        lon, lat = (u - .5) * (2 * np.pi), (.25 - v) * (2 * np.pi)

        def controls(field):
            n = field.shape[1]
            padded = cv2.copyMakeBorder(field, 1, 1, 0, 0, cv2.BORDER_REPLICATE)
            return cv2.split(cv2.remap(padded, u * n - .5, v * n + 1, cv2.INTER_CUBIC,
                                       borderMode=cv2.BORDER_WRAP))

        region, mineral, habitat, tone = controls(self.regions)
        dx, dy, dz, patch = controls(self.warp)
        c = np.cos(lat)
        unit = cv2.merge((c * np.cos(lon), c * np.sin(lon), np.sin(lat)))
        warp = cv2.merge((dx, dy, dz))

        def warped(amount):
            p = unit + amount * warp
            return p / np.sqrt((p * p).sum(axis=2, keepdims=True))

        sand = self.layer(warped(.0026), "sand", self.age / 10.7 + .13,
                          region + .48 * patch, 5.0)
        stone = self.layer(warped(-.0014), "stone", self.age / 21.3 + .46,
                           mineral - .43 * patch, 3.9)
        canopy = self.layer(warped(.0019), "canopy", self.age / 13.1 + .72,
                            habitat - .65 * patch, 3.6)
        # Broad sand sheets give way to stonier patches. The canopy has a
        # distinct mask, scale and timescale even at the same location.
        stony = smooth(-1.3, 1.3, mineral + .52 * patch)
        sand = blend(sand, stone, .32 * stony)
        variation = .38 * tone + .27 * patch + .20 * region
        result[rows, cols] = cv2.merge((sand, stone, canopy, variation, habitat)).reshape(-1, 5)[:count]
        return cv2.split(result)
