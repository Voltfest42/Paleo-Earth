"""Temporal continuity, frame independence and climate consistency."""
import json
import unittest

import numpy as np

from biomes import LandDetail, value_noise
import paleoland
from reference_data import HERE, TEMP


class BiomeTests(unittest.TestCase):
    def test_spherical_noise(self):
        def field(age):
            return value_noise(42, age, 430, 10, 256)
        current = field(200)
        self.assertEqual(current.dtype, np.float32)
        for pole in (current[0], current[-1]):
            self.assertEqual(float(np.ptp(pole, axis=0).max()), 0)
        seam = np.abs(current[:, 0] - current[:, -1]).mean()
        self.assertLess(seam, 1.5 * np.abs(np.diff(current, axis=1)).mean())
        self.assertLess(np.abs(field(199.99) - field(200.01)).max(), .001)
        self.assertGreater(np.abs(field(205) - current).mean(), .2)
        np.testing.assert_array_equal(field(200), current)

    def test_material_knot_and_stripe_independence(self):
        rng = np.random.default_rng(42)
        tiles = {key: (i, tuple(rng.standard_normal((64,64), dtype=np.float32) for _ in range(2)))
                 for i, key in enumerate(("sand", "stone", "canopy"))}
        detail = LandDetail(123, 205, tiles)
        xyz = rng.standard_normal((16, 32, 3), dtype=np.float32)
        xyz /= np.linalg.norm(xyz, axis=2, keepdims=True)
        field = lambda t: detail.layer(xyz, "sand", t, xyz[..., 0], 5)
        np.testing.assert_allclose(field(12-1e-5), field(12+1e-5), atol=1e-5)
        land = (rng.random((32, 256)) > .7).astype(np.float32)
        full = detail.sample(land, 32)
        split = detail.sample(land[16:], 48)
        for a,b in zip(full, split):
            np.testing.assert_allclose(a[16:], b, atol=1e-5)
            self.assertFalse(a[land == 0].any())

    def test_background_climate(self):
        self.assertEqual(paleoland.temperature_ages(65), (60, 70))
        if not TEMP.is_file():
            self.skipTest("Project climate grids unavailable")
        dem, t0, t1, *_ = paleoland.paths(65)
        self.assertEqual(dem.name, "14_paleodem_65.nc")
        grid = .5 * (paleoland.temperature(t0) + paleoland.temperature(t1))
        mean = np.average(grid.mean(1), weights=np.cos(np.deg2rad(np.arange(-90, 91))))
        data = HERE.parent / "data"
        timeline = json.loads((data / "climate.json").read_text(encoding="utf-8"))
        keys = json.loads((data / "keyframes.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(float(mean), timeline["65"]["tempC"], places=2)
        for age in range(61,70):
            expected = np.interp(age, [60,70], [timeline["60"]["tempC"], timeline["70"]["tempC"]])
            if age == 66:
                cold = paleoland.temperature(TEMP.parent / "065_temp.csv")
                expected = np.average(cold.mean(1), weights=np.sin(np.linspace(0, np.pi, len(cold))))
            self.assertAlmostEqual(timeline[str(age)]["tempC"], expected, places=2)
        event = next(k for k in keys if k["id"] == "kpg_extinction")
        self.assertEqual(event["ma"], 66)
        self.assertEqual(event["climateData"], timeline["66"])
