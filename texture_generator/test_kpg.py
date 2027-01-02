"""Paired K–Pg footprints, marine crater and isolated impact winter."""
from types import SimpleNamespace
from unittest import TestCase, skipUnless

import cv2
import numpy as np

import kpg
from plate_model import Model, xyz
import yucatan


def inside(site, age):
    return cv2.imread(str(kpg.footprint_path(site, age)), cv2.IMREAD_UNCHANGED) >= 128


class KpgTests(TestCase):
    def test_deccan_outlines(self):
        try:
            model = Model.installed()
        except FileNotFoundError as e:
            self.skipTest(str(e))
        centre, east = xyz(np.array([[76, 21.5], [166, 0]]))
        local = np.stack((east, np.cross(centre, east), centre))
        polygons = kpg.outcrops(model)
        areas = {}
        for age, pose in kpg.INDIA.items():
            basis = local @ model.stage(0, age, 501).T
            np.testing.assert_allclose(yucatan.local_axes(*pose), basis, atol=1e-7)
            outline = inside("deccan-traps", age)
            mapped = kpg.deccan_mask(model, polygons, age)
            self.assertLess(np.count_nonzero(mapped != outline), .025*mapped.sum())
            _, x, y = kpg.grid("deccan-traps", age)
            self.assertTrue(outline[np.hypot(x+10, y+107) < 20].any())
            if age == 67:
                self.assertLess(y[outline].max(), 0)
            areas[age] = outline.sum()*np.cos(np.deg2rad(pose[1]))
        self.assertLess(areas[67]*5, areas[66])
        self.assertLess(areas[66], areas[65])

    def test_chicxulub_outlines(self):
        for age in (66, 65):
            _, x, y = kpg.grid("chicxulub", age)
            r = np.hypot(x, y)
            field = cv2.imread(str(kpg.footprint_path("chicxulub", age)), cv2.IMREAD_UNCHANGED)
            # One master texel of tolerance at the 190 km locator. The glow
            # must reach zero before the crop edge at both dates.
            self.assertTrue((field[r < 185] >= 128).all())
            self.assertFalse((field[r > 195] >= 128).any())
            self.assertFalse(field[[0,-1]].any() or field[:,[0,-1]].any())

    def test_flooded_crater(self):
        bed = np.full((1800, 3600), -160., np.float32)
        kpg.flooded_crater(bed)
        z = bed[yucatan.REGION]
        x, y = yucatan.coordinates(66)
        radius = np.hypot(x, y)
        self.assertTrue((z < 0).all())
        self.assertLess(z.flat[radius.argmin()], -900)
        self.assertGreater(z.flat[np.hypot(x, y+94).argmin()], -90)
        self.assertLess(z.flat[np.hypot(x, y-94).argmin()], -120)
        self.assertFalse((z[radius >= 145] != -160).any())

    @skipUnless(kpg.WINTER.exists(), "Local temperature grids unavailable")
    def test_short_winter(self):
        r = SimpleNamespace(ages=(65, 70), age=66, offsets=[np.zeros((360, 720, 3), np.float32)])
        field = kpg.winter(r)
        weights = np.sin((np.arange(len(field))+.5)*np.pi/len(field))
        self.assertAlmostEqual(np.average(field.mean(1), weights=weights), 8.09, places=2)
        for age in (67, 65):
            r.age = age
            with self.assertRaises(ValueError):
                kpg.winter(r)
