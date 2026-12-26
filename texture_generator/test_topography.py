"""Regression checks for relief color and seam patches."""
import json
import unittest

import numpy as np

from topography import HERE, MASTER_WIDTH, PALETTE, colors, repair, tint


class ReliefTests(unittest.TestCase):
    def test_map_key(self):
        palette = json.loads(PALETTE.read_text(encoding="utf-8"))
        lut, zero = colors()
        for side in ("land", "ocean"):
            for h, color in palette[side]:
                index = max(h, 1) if side == "land" else -h
                self.assertEqual(bytes(lut[zero + index]).hex(), color[1:])
        # A small positive height must stay green even when it rounds to zero.
        height = np.array([[-9000, 0, .03, 9000]]*2, np.float32)
        expected = [lut[0], lut[zero], lut[zero+1], lut[-1]]
        np.testing.assert_array_equal(tint(height, 4)[0], expected)

    def test_antimeridian(self):
        z = np.full((16, 32), -4200, np.float32)
        z[:, 0] = 40
        z[6:9, :5] = 650
        repair(z, 0)
        self.assertEqual(z[4, 0], -4200)
        self.assertEqual(z[7, 0], 650)

    def test_clone_brush_bounds(self):
        for age in (10, 15, 20, 25, 30):
            with np.load(HERE / f"topography_edits/{age}Ma.npz") as brush:
                for name in ("x", "y", "source_x", "source_y"):
                    self.assertEqual(brush[name].shape, brush["opacity"].shape)
                    self.assertLess(brush[name].max(), MASTER_WIDTH if name.endswith("x") else MASTER_WIDTH//2)
