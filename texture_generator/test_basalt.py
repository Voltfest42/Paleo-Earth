"""Small deterministic tests without an installed plate model or 8K bakes."""
import json
from unittest import TestCase

import cv2
import numpy as np

import basalt
import study_siberia as s


class FloodBasalt(TestCase):
    def test_installed_rock_outlines(self):
        root = s.OUTPUT.parents[2]
        events = json.loads((root / "data/regional-events.json").read_text(encoding="utf-8"))
        view = next(e for e in events if e["id"] == "siberian-traps")["views"][0]
        x, y = view["origin"]
        width = view["gridWidth"]
        self.assertEqual(width, s.WIDTH)
        centroids = []
        for age, spec in zip((252, 251, 250), view["masks"], strict=True):
            self.assertEqual(spec["frames"], [f"{age}ma"])
            self.assertEqual(spec["file"], f"basalt_{age}ma.png")
            mask = cv2.imread(str(root / "textures/events/siberian-traps" / spec["file"]), cv2.IMREAD_UNCHANGED)
            self.assertEqual(mask.shape, (416, 832))
            self.assertEqual(mask.dtype, np.uint8)
            self.assertFalse(mask[[0, -1]].any() or mask[:, [0, -1]].any())
            def sample(lon, lat):
                return mask[int((90-lat)*width/360)-y, int((lon+180)*width/360)-x]
            self.assertGreaterEqual(sample(view["target"]["lon"], view["target"]["lat"]), 128)
            self.assertGreaterEqual(sample(42.5, 55.8), 128)
            # The illustrated ash at Angara lies beyond the rock outline.
            self.assertLess(sample(56.77, 58.26), 128)
            row, col = np.where(mask >= 128)
            cell = 2*np.pi*6371/width
            area = cell**2 * np.sin((row+.5+y)*2*np.pi/width).sum()
            self.assertAlmostEqual(area, 623000, delta=15000)
            centroids.append(col.mean())
        self.assertTrue(np.all(np.diff(centroids) < -10))

    def setUp(self):
        y, x = np.mgrid[-100:101:2, -100:101:2].astype("f")
        self.grid = x, y, 100*np.sin(y/30), 88-np.hypot(x, y)
        self.sheets = [(1., [(0, 0, 60, 33, 25)])]

    def render(self, age):
        return basalt.field(*self.grid, self.sheets, 123, s.WEATHER[age])

    def test_weathering_preserves_the_footprint(self):
        original = self.render(252)
        self.assertTrue(np.array_equal(original["rgb"], self.render(252)["rgb"]))
        self.assertGreater(original["fresh"].max(), .9)
        previous = original["coverage"]
        for age in [251, 250]:
            layers = self.render(age)
            coverage = layers["coverage"]
            self.assertTrue(np.all(coverage <= previous))
            self.assertGreater(coverage.sum(), 0)
            self.assertLess(coverage.sum(), previous.sum())
            self.assertTrue(np.all(layers["fresh"] <= coverage))
            previous = coverage

    def test_no_modification_beyond_mapped_rocks(self):
        layers = self.render(252)
        outside = self.grid[-1] <= 0
        self.assertFalse(layers["coverage"][outside].any())
        for channel, pixel in (("normal", [32768, 32768, 65535]),
                               ("diffuse", [20000, 30000, 15000]), ("roughness", 41000)):
            image = np.empty(outside.shape + np.shape(pixel), np.uint16)
            image[...] = pixel
            basalt.composite(image, channel, layers, (2.6, 4.9), 13)
            self.assertTrue((image[outside] == pixel).all())
            self.assertTrue((image[~outside] != pixel).any())
            if channel == "normal":
                length = np.linalg.norm(image.astype("f")/32767.5 - 1, axis=2)
                self.assertLess(np.abs(length - 1).max(), 3e-5)

    def test_plate_motion_keeps_features_fixed_in_material_space(self):
        angle = np.deg2rad(360 * 40 / s.WIDTH)
        c, t = np.cos(angle), np.sin(angle)
        back = np.array([[c, t, 0], [-t, c, 0], [0, 0, 1]])
        y, x = np.mgrid[650:690, 5000:5100]
        a = s.local_coordinates(x, y, np.eye(3))
        b = s.local_coordinates(x+40, y, back)
        for expected, result in zip(a, b):
            np.testing.assert_allclose(result, expected, atol=1e-5)
