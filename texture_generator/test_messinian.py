"""Exercise the lowstand without a GPlates installation or an 8K bake."""
from unittest import TestCase

import numpy as np

import messinian
import paratethys
from frames import FRAMES
from build_reconstruction import preserve_shelves
import topography


class BasinTests(TestCase):
    def setUp(self):
        # A synthetic connected basin, a narrow channel and two outside seas.
        self.bed = np.full((1800, 3600), 30, np.float32)
        self.bed[500:570, 1700:1740] = -400
        self.bed[539:541, 1730:1810] = -150
        self.bed[510:580, 1800:2150] = -800
        self.bed[500:530, 1840:1880] = -2500
        self.bed[540:560, 1970:2010] = -3000
        self.bed[455:485, 2100:2160] = -1900

    def test_isolation_and_local_depth(self):
        with self.assertRaisesRegex(ValueError, "escaped"):
            messinian.water_level(self.bed)
        messinian.close_gateway(self.bed)
        levels = messinian.water_level(self.bed)
        self.assertEqual(levels[540, 1725], 0)
        self.assertEqual(levels[470, 2130], 0)
        self.assertEqual(levels[510, 1850], -1795)
        self.assertEqual(levels[550, 1990], -1664)
        land = self.bed > levels
        self.assertTrue(land[540, 1742])
        self.assertTrue(land[550, 1910])
        self.assertFalse(land[510, 1850])
        self.assertFalse(land[550, 1990])
        self.assertFalse(land[540, 1725])

    def test_regional_hypsometry(self):
        bed = np.array([[-600, -2000, -1800, 25], [-600, -200, 0, 25]], np.float32)
        level = np.array([[-1800, -1800, -1800, 0], [0, 0, 0, 0]], np.int16)
        image = topography.tint(bed, 4, water_level=level)
        reference = topography.tint(bed, 4)
        np.testing.assert_array_equal(image[1], reference[1])
        np.testing.assert_array_equal(image[0, 1:], reference[1, 1:])
        np.testing.assert_array_equal(image[0, 0], [238, 181, 95])

    def test_drawdown_and_last_lowstand(self):
        self.assertEqual(set(messinian.STAGES),
                         {a for a, row in FRAMES.items() if row.get("scenario") == "messinian"})
        messinian.close_gateway(self.bed)
        surfaces = {}
        for age, stage in messinian.STAGES.items():
            levels = messinian.water_level(self.bed, stage)
            self.assertEqual(levels[540, 1725], 0)
            self.assertEqual(levels[470, 2130], 0)
            self.assertEqual(levels[510, 1850], stage["west_m"])
            self.assertEqual(levels[550, 1990], stage["east_m"])
            surfaces[age] = levels[510, 1850]
        self.assertGreater(surfaces[5.59], surfaces[5.56])
        self.assertGreater(surfaces[5.56], surfaces[5.5])
        self.assertGreater(surfaces[5.44], surfaces[5.34])
        self.assertNotIn(5.33, surfaces)

    def test_caspian_local_terrace(self):
        bed = np.full((180, 360), 80, np.float32)
        bed[44:54, 227:234] = 40
        bed[50, 230] = -80
        bed[46, 224] = 40  # disconnected lowland
        original = bed.copy()
        paratethys.restore(bed, 5)
        np.testing.assert_array_equal(bed, original)
        for age in (10, 15):
            paratethys.restore(bed, age)
            self.assertEqual(bed[50, 230], -80)
            self.assertEqual(bed[50, 231], 0)
            self.assertEqual(bed[46, 224], 40)
            self.assertEqual(np.count_nonzero(bed != original), 69)
        bed[45, 220:232] = 40
        with self.assertRaises(ValueError):
            paratethys.restore(bed, 10)

    def test_shallow_shelves_retreat_locally(self):
        left = np.full((180, 360), 40, np.float32)
        left[80:100, 30:100] = 0
        left[50, 190] = 0  # exclude the reviewed Mediterranean
        right = left.copy()
        right[80:100, 70:100] = 40
        right[50, 190] = 40
        counts = []
        for fraction in (.03, .1, .2):
            surface = left * (1-fraction) + right * fraction
            preserve_shelves(surface, left, right, fraction)
            self.assertGreater(surface[50, 190], 0)
            self.assertEqual(surface[90, 50], 0)
            counts.append(np.count_nonzero(surface == 0))
        self.assertGreater(counts[0], counts[1])
        self.assertGreater(counts[1], counts[2])

    def test_normals_follow_bed_not_artificial_uplift(self):
        bed = np.full((24, 48), -2500, np.float32)
        bed[:, 20:] = -750
        bed[:, 33:] = 0
        levels = np.full_like(bed, -1664, dtype=np.int16)
        levels[:, 33:] = 0
        inputs = messinian.prepare_surface(dict(dem=bed, height=np.zeros_like(bed),
                                                coastal=np.zeros_like(bed)), levels)
        self.assertAlmostEqual(float(inputs["height"][12, 8]), -1664, places=2)
        self.assertAlmostEqual(float(inputs["height"][12, 27]), -750, places=2)
        self.assertEqual(inputs["height"][12, 40], 0)
        self.assertEqual(inputs["dem"][12, 8], -836)
        self.assertEqual(inputs["dem"][12, 27], 914)
        self.assertEqual(bed[12, 27], -750)
