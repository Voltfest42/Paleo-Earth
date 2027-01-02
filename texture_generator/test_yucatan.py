"""Checks for the plate-attached shelf and the pre/post-impact transition."""
from unittest import TestCase, skipUnless

import cv2
import numpy as np

import earth
from frames import FRAMES
from plate_model import Model, xyz
import yucatan as shelf


class ShelfTests(TestCase):
    def test_positions_follow_plate_205(self):
        try:
            model = Model.installed()
        except FileNotFoundError as e:
            self.skipTest(str(e))
        # Impact Earth coordinates of Chicxulub. Transport the entire local basis
        # so the Gulf-facing slope stays on the correct side as the plate turns.
        lon, lat = -(89+25/60+53/3600), 21+18/60+42/3600
        centre = xyz(np.array([[lon, lat]]))[0]
        east = xyz(np.array([[lon+90, 0]]))[0]
        local = np.stack((east, np.cross(centre, east), centre))
        for age in shelf.POSE:
            with self.subTest(age=age):
                expected = local @ model.stage(0, age, 205).T
                np.testing.assert_allclose(shelf.axes(age), expected, atol=1e-7)

    def test_controls_and_unscheduled_dates(self):
        self.assertNotIn(56, FRAMES)
        for age in (66, 67):
            self.assertTrue(FRAMES[age]['exactOnly'])
            self.assertNotIn('event', FRAMES[age])
        for age in (50, 75, 0, 252):
            z = np.full((18, 36), 31., np.float32)
            shelf.restore(z, age)
            np.testing.assert_array_equal(z, 31.)
        with self.assertRaises(ValueError):
            shelf.restore(z, 66)

    @skipUnless(shelf.source(65).exists(), "Local PaleoDEMs unavailable")
    def test_marine_platform(self):
        for age in shelf.REGULAR + shelf.RECONSTRUCTED:
            with self.subTest(age=age):
                # For intermediate dates use a dry test platform. The regional
                # correction must not depend on anchor interpolation creating water.
                bed = (earth.load_dem(shelf.NATIVE, shelf.source(age)) if age in shelf.REGULAR
                       else np.full((1800, 3600), 120., np.float32))
                before = bed.copy()
                shelf.restore(bed, age)
                x, y = shelf.coordinates(age)
                after = bed[shelf.REGION]
                r = np.hypot(x, y)
                wet = (after <= 0).astype(np.uint8)
                row, col = np.unravel_index(r.argmin(), r.shape)
                cv2.floodFill(wet, None, (int(col), int(row)), 2, flags=4)
                self.assertTrue((wet[r <= 100] == 2).all())
                self.assertEqual(wet.flat[np.hypot(x-60, y-220).argmin()], 2)
                self.assertTrue((bed <= before).all())
                self.assertFalse((after[r >= 400] != before[shelf.REGION][r >= 400]).any())
                self.assertTrue((bed[before <= -1300] == before[before <= -1300]).all())
                self.assertEqual(np.count_nonzero(bed != before),
                                 np.count_nonzero(after != before[shelf.REGION]))
                depth = -after[row, col]
                if age >= 66:
                    self.assertTrue(100 < depth < 220, depth)
                elif age >= 60:
                    # IODP M0077A, approximately 54 km west and 15 km north.
                    drill = -after.flat[np.hypot(x+54, y-15).argmin()]
                    self.assertTrue(600 < drill < 700, drill)
                else:
                    self.assertTrue(200 < depth < 450, depth)
