"""Verify registration, source selection, metrics and native GPlates integration."""
import re
from unittest import TestCase

import cv2
import numpy as np

from build_reconstruction import candidate_index, install_scheduled
from plate_model import BORDERS, Model, ROT, TERRANES, partition, paths, political_lines, xyz
from reconstruct import Reconstruction, area_fraction, bracket, offset_field, warp
from reference_data import HERE
from validate_reconstruction import scores


class RegistrationTests(TestCase):
    def test_scheduled_rebuilds(self):
        for age, index, anchors in [(5.5, 115, (5, 10)), (6, 116, (5, 10)),
                                    (66, 118, (65, 70)), (67, 130, (65, 70)),
                                    (251, 129, (250, 255)), (252, 120, (250, 255))]:
            self.assertEqual(candidate_index(age), index)
            self.assertEqual(candidate_index(age, index), index)
            self.assertEqual(bracket(age), anchors)
        for age, index in [(0.021, 110), (5, 2), (5.5, 116), (6, 117), (7, 115)]:
            with self.assertRaises(ValueError):
                candidate_index(age, index)
        for age in (.021, 5, 7, 251, 252):
            with self.assertRaises(ValueError):
                install_scheduled(age)

    def test_irregular_brackets(self):
        self.assertEqual(bracket(5.75), (5, 10))
        self.assertEqual(bracket(5, validation=True), (0, 10))
        for age, expected in [(1, (0, 5)), (4.25, (0, 5)), (66, (65, 70)),
                              (127, (125, 130)), (251.9, (250, 255)), (539.5, (535, 540))]:
            self.assertEqual(bracket(age), expected)
        self.assertEqual(bracket(125, validation=True), (120, 130))
        for age in [-2, 0, 125, 540, float("nan")]:
            with self.assertRaises(ValueError):
                bracket(age)
        with self.assertRaises(ValueError):
            bracket(127, validation=True)

    def test_rotation_and_seam(self):
        # A quarter turn toward negative longitude in a back-projection.
        matrix = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]])
        ids = np.ones((90, 180), np.int16)
        z = np.arange(ids.size, dtype=np.float32).reshape(ids.shape)
        np.testing.assert_array_equal(warp(z, offset_field(ids, {1: np.eye(3)})), z)
        field = offset_field(ids, {1: matrix})
        np.testing.assert_array_equal(warp(z, field, categorical=True), np.roll(z, 45, axis=1))
        empty = offset_field(-ids, {})
        np.testing.assert_array_equal(warp(z, empty), z)

    def test_wrap_and_poles(self):
        seam = np.array([[170, -10], [-170, -10], [-170, 10], [170, 10], [170, -10]])
        cap = np.array([[-135, 80], [-45, 80], [45, 80], [135, 80], [-135, 80]])
        ids, _ = partition([(2, seam), (3, cap)], 720)
        self.assertEqual(ids[180, 0], 2)
        self.assertEqual(ids[180, -1], 2)
        self.assertEqual(ids[180, 360], -1)
        self.assertTrue((ids[0] == 3).all())
        self.assertTrue((ids[-1] == -1).all())
        self.assertEqual(len(list(paths(seam, 720))), 2)
        lines = political_lines([(2, seam)], 720)
        self.assertFalse(lines[:, 180:540].any())

    def test_overlap_priority(self):
        def box(x):
            return np.array([[-x, -x], [x, -x], [x, x], [-x, x], [-x, -x]])
        for parts in ([(1, box(20)), (2, box(5))], [(2, box(5)), (1, box(20))]):
            labels, ambiguous = partition(parts, 360)
            self.assertEqual(labels[90, 180], 2)
            self.assertTrue(ambiguous[90, 180])
            self.assertEqual(labels[90, 192], 1)
            self.assertFalse(ambiguous[90, 192])

    def test_fit_and_blend(self):
        shape = (180, 360)
        field = np.zeros((*shape, 3), np.float32)
        r = Reconstruction(127, (125, 130), np.ones(shape), np.zeros(shape), (field, field))
        a = np.ones(shape, np.float32)
        b = a * 11
        np.testing.assert_allclose(r.fit(a, b).interpolate(a, b), 5.)
        np.testing.assert_array_equal(r.interpolate(b, b), b)

    def test_geographic_scores(self):
        truth = np.ones((90, 180), np.float32)
        truth[:, :90] = -1
        self.assertAlmostEqual(area_fraction(truth > 0), .5)
        self.assertTrue(all(v == 0 for v in scores(truth, truth).values()))
        shift = scores(np.roll(truth, 1, axis=1), truth)
        self.assertAlmostEqual(shift["land_water_error_pct"], 100/90, places=3)
        self.assertGreater(shift["coast_mean_km"], 100)


class GPlatesTests(TestCase):
    def setUp(self):
        try:
            self.model = Model.installed()
        except FileNotFoundError as e:
            self.skipTest(str(e))

    def test_rotations_against_native_pole(self):
        # Compare our batch basis vectors to the independent CLI pole query,
        # including a non-integer age. Plate 101 changes parent at 306 Ma.
        for age in (127.5, 310):
            output = self.model.run(HERE, "equivalent-total-rotation", "-t", str(age),
                                    "-p", "101", "-r", self.model.directory / ROT)
            lat, lon, angle = map(float, re.search(r"\(([^)]+)\)", output)[1].split(","))
            pole = xyz(np.array([[lon, lat]]))[0]
            direct, _ = cv2.Rodrigues(pole*np.deg2rad(angle))
            np.testing.assert_allclose(self.model.rotations(age)[101], direct, atol=2e-5)
        ab = self.model.stage(127.5, 310, 101)
        np.testing.assert_allclose(self.model.stage(310, 127.5, 101) @ ab, np.eye(3), atol=1e-10)

    def test_model_grid(self):
        for age in (4.5, 127, 539.5):
            parts = self.model.reconstruct(age, TERRANES)
            ids, _ = partition(parts, 720)
            self.assertGreater(len(np.unique(ids)), 30)
            self.assertTrue(set(np.unique(ids)) - {-1} <= self.model.rotations(age).keys())
        self.assertGreater(len(self.model.reconstruct(127, BORDERS)), 100)
