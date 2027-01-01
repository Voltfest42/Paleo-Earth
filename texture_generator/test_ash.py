"""Ground-ash tests without local masters or GPlates."""
from unittest import TestCase

import numpy as np

import study_ash as ash


class AshStudy(TestCase):
    def setUp(self):
        y, x = np.mgrid[-1000:1000:12, -1400:2600:12].astype('f')
        self.x, self.y = x, y
        self.zero = np.zeros_like(x)

    def render(self, relief=0, slope=0):
        return ash.field(self.x, self.y, self.zero + relief, self.zero + slope,
                         self.zero + 1, 52571)

    def test_overlap_and_repeatability(self):
        first, second = self.render(), self.render()
        for name, material in first.items():
            for channel, value in material.items():
                np.testing.assert_array_equal(value, second[name][channel])
                self.assertGreaterEqual(value.min(), 0)
                self.assertLessEqual(value.max(), 1)
        local, wide = (first[k]["coverage"] for k in ("regional", "wide"))
        self.assertTrue(np.all(wide >= local))
        self.assertGreater(local.max(), .5)
        far_east = self.x > 1200
        self.assertLess(local[far_east].max(), ash.THRESHOLD)
        self.assertGreater(wide[far_east].max(), ash.THRESHOLD)
        self.assertFalse(wide[self.x < -1000].any())

    def test_terrain_retention(self):
        flat, ridge = self.render(), self.render(220, 25)
        for name in flat:
            low, high = flat[name]["coverage"], ridge[name]["coverage"]
            self.assertTrue(np.all(high <= low))
            self.assertGreater(high.sum(), 0)
            self.assertLess(high.sum(), low.sum() / 2)

    def test_ground_exclusions(self):
        land, lake, ice, snow, rock = np.eye(5, 6, dtype=np.uint8) * 255
        weight = ash.ground(255-land, lake, ice, snow, rock)
        np.testing.assert_array_equal(weight, [0, 0, 0, 0, 0, 1])

    def test_distance_is_relative_to_rock(self):
        rock = np.zeros((70, 70), bool)
        rock[18:23, 18:23] = True
        weight = np.full(rock.shape, ash.THRESHOLD / 2)
        self.assertEqual(ash.reach_km(weight, rock), 0)
        weight[32, 20] = ash.THRESHOLD
        self.assertEqual(ash.reach_km(weight, rock), round(10*2*np.pi*6371/ash.WIDTH))
