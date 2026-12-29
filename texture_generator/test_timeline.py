"""Check the full reconstruction schedule independently of the 8K output."""
import unittest

import cv2
import numpy as np

import generate
import materials
import paleoland
from review_timeline import viewpoints
from frames import FRAMES
from timeline import AGES


class TimelineTests(unittest.TestCase):
    def test_schedule(self):
        views = viewpoints()
        self.assertEqual(list(views), [0, .021, *range(5, 541, 5)])
        self.assertEqual(views[305][0], "Carboniferous")
        for age in AGES[1:]:
            if FRAMES[age]["source"] != "paleodem":
                continue
            ts = paleoland.temperature_ages(age)
            self.assertEqual(np.mean(ts), age)
            self.assertEqual(len(ts), 2 if age == 65 or age in range(455, 540, 10) else 1)
            sheets = paleoland.ICE_SOURCES.get(age, ())
            if len(sheets) == 2:
                self.assertEqual(sheets, (age - 5, age + 5))

    @unittest.skipUnless(paleoland.RAIN.is_file(), "Local working data unavailable")
    def test_archive_coverage(self):
        for age in AGES[1:]:
            if FRAMES[age]["source"] != "paleodem":
                continue
            with self.subTest(age=age):
                for path in paleoland.paths(age):
                    self.assertTrue(path.is_file(), path)
                self.assertEqual(paleoland.precipitation(age).shape, (181, 360))

    @unittest.skipUnless(paleoland.RAIN.is_file(), "Local working data unavailable")
    def test_interpolation_and_reuse(self):
        settings = generate.read_settings()
        cache = {}
        cv2.setNumThreads(2)
        for age in (65, 305, 455):
            data = paleoland.prepare(age, 512, settings, noise_maps=cache)
            if age in (65, 455):
                _, t0, t1, *_ = paleoland.paths(age)
                expected = .5 * (paleoland.temperature(t0) + paleoland.temperature(t1))
                np.testing.assert_array_equal(data["climate"][0], expected)
            cached = materials.surface(data, settings, 128, 256, {})
            del data["noise_maps"]
            plain = materials.surface(data, settings, 128, 256, {})
            for a, b in zip(cached[1:], plain[1:]):
                np.testing.assert_array_equal(a, b)
            self.assertEqual(bool(cached[0]["ice"].max() > .9), age != 65)
            self.assertEqual(bool(cached[0]["vegetation"].any()), age < 445)
        self.assertEqual(len(cache), 4)


if __name__ == "__main__":
    unittest.main()
