"""Fast math checks plus regression tests against a completed, unedited 0 Ma bake."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

import earth
import generate
import review
from materials import MASKS, noise_source, normal_vectors, slopes, surface, terrain_noise
from reference_data import HERE, WORK

OUT = HERE / "output/0Ma"


class MathTests(unittest.TestCase):
    def test_normal_profiles(self):
        self.assertEqual(review.normal_scales(), {"current": .1, "new": 2.0})
        for tier, size, previous in [("high", 4, 2), ("medium", 2, 1), ("low", 1, 1)]:
            widths = generate.TIERS[tier]
            self.assertEqual(widths, (1024*size, 1024*size, 1024*previous))
            self.assertEqual(review.map_path(OUT, 62, tier, "normal").name, f"earth_normal_{size}k_62.jpg")
            old = review.map_path(HERE.parent, 62, tier, "normal", original=True)
            self.assertEqual(old.parent, HERE.parent / "textures" / "surface_legacy" / tier)
            self.assertEqual(old.name, f"earth_normal_{previous}k_62.jpg")
            prior = review.PREVIOUS_TIER.get(tier, tier)
            self.assertEqual(review.map_path(OUT, 62, prior, "normal").name, old.name)

    def test_longitude_wrap_and_poles(self):
        field = np.zeros((4, 8), np.float32)
        field[0, -1] = 1
        a = earth.sample(field, 16, 0, 8)
        self.assertAlmostEqual(float(a[0, 0]), .25)
        self.assertTrue(np.all(a[-1] == 0))
        lon = np.array([-np.pi, np.pi], np.float32)
        noise = terrain_noise(noise_source(91), np.array([[.4]], np.float32), lon, 100)
        self.assertAlmostEqual(float(noise[0, 0]), float(noise[0, 1]), places=3)

    def test_normal_convention_and_scale(self):
        heights = np.arange(32, dtype=np.float32).reshape(4, 8)
        dx, dy = slopes(heights, 8, 1, 3)
        n = normal_vectors(dx, dy, 1000)
        self.assertLess(float(n[0, 2, 0]), 0)
        self.assertGreater(float(n[0, 2, 1]), 0)
        np.testing.assert_allclose(np.linalg.norm(n, axis=2), 1, atol=1e-6)

    def test_linear_downscale(self):
        a = np.broadcast_to(np.array([0, 65535, 0, 65535], np.uint16)[None, :, None], (2,4,3))
        self.assertEqual(int(generate.reduce_map(a, "diffuse", 2)[0, 0, 0]), 188)
        self.assertEqual(int(generate.reduce_map(a[..., 0], "roughness", 2)[0, 0]), 128)

    def test_brush_alpha_and_mask_lock(self):
        with tempfile.TemporaryDirectory() as testdir, patch.object(generate, "MASTER_WIDTH", 8):
            folder = Path(testdir)
            brush = np.zeros((4, 8, 4), np.uint8)
            brush[:, :, :3] = 255
            brush[0, 0] = [0, 0, 255, 255]
            cv2.imwrite(str(folder / "diffuse.png"), brush)
            edits = generate.read_overrides(folder, 4)
            self.assertListEqual(edits["diffuse"][0,0].tolist(), [255, 0, 0, 64])
            current = np.zeros((2, 4, 3), np.float32)
            painted = generate.paint(current, generate.normalized(edits["diffuse"]))
            self.assertAlmostEqual(float(painted.sum()), 64/255)
            cv2.imwrite(str(folder / "land.png"), brush)
            with self.assertRaises(ValueError):
                generate.read_overrides(folder, 4)

    def test_handpainted_normals_are_normalized(self):
        current = np.array([[[0,0,1]]], np.float32)
        edits = np.array([[[1,.5,.5,.5]]], np.float32)
        n = generate.paint(current, edits, normal=True)
        np.testing.assert_allclose(n, [[[2**-.5, 0, 2**-.5]]], atol=1e-6)

    def test_ocean_brush_threshold_and_alpha(self):
        with tempfile.TemporaryDirectory() as testdir, patch.object(generate, "MASTER_WIDTH", 8):
            folder = Path(testdir)
            for dtype, maximum in [(np.uint8, 255), (np.uint16, 65535)]:
                brush = np.zeros((4, 8, 4), dtype)
                brush[:, :, 2] = maximum
                brush[1, :, 3] = [maximum, maximum//2, maximum//2+1, 0, 0, 0, 0, maximum]
                cv2.imwrite(str(folder / "deep_ocean.png"), brush)
                edits = generate.read_overrides(folder, 8)
                ref = np.full((4, 8), 255, np.uint8)
                land = generate.expected_land(ref, edits)
                self.assertEqual(land[1].tolist(), [0,255,0,255,255,255,255,0])
                self.assertTrue(np.all(ref == 255))

    def test_ocean_stroke_overrides_all_materials_at_both_edges(self):
        shape = (16, 32)
        blank = np.zeros(shape, np.float32)
        ones = np.ones_like(blank)
        dem = -4000 * ones
        inputs = dict(dem=dem, noise=noise_source(72), height=np.arange(512, dtype=np.float32).reshape(shape),
                      snow=blank, glacier=blank, lake=blank, climate=(blank, blank, blank),
                      detail=blank, land_color=np.zeros((*shape,3), np.uint8))
        cfg = generate.read_settings()
        deep = surface(inputs, cfg, 0, 16, {})
        dem[:, 0], dem[:, -1] = 100, -1
        patch = blank.copy()
        patch[5, [0, -1]] = 1
        other = {name: ones for name in MASKS[1:]}
        before = surface(inputs, cfg, 0, 16, other)
        after = surface(inputs, cfg, 0, 16, dict(other, deep_ocean=patch))
        for key in MASKS:
            self.assertFalse(after[0][key][patch == 1].any())
        for i in range(1,4):
            np.testing.assert_array_equal(after[i][patch == 1], deep[i][patch == 1])
            np.testing.assert_array_equal(after[i][patch == 0], before[i][patch == 0])
        self.assertEqual(dem[5, 0], 100)

    def test_synthetic_ice_on_submerged_bed_and_no_bathymetric_relief(self):
        shape = (16,32)
        ones = np.ones(shape, np.float32)
        blank = np.zeros_like(ones)
        dem = -200 * ones
        inputs = dict(dem=dem, noise=noise_source(72), height=blank, snow=blank,
                      glacier=blank, lake=blank, climate=(blank, blank, blank), detail=blank,
                      land_color=np.zeros((*shape,3), np.uint8))
        cfg = generate.read_settings()
        masks, original, normal, rough = surface(inputs, cfg, 0, 16, {})
        dem[:] = -7000
        _, deep, deep_n, deep_r = surface(inputs, cfg, 0, 16, {})
        for a,b in [(original,deep), (normal,deep_n), (rough,deep_r)]:
            np.testing.assert_array_equal(a, b)
        stroke = np.zeros((*shape,2), np.float32)
        stroke[5, 4] = [1,1]
        painted, color, _, _ = surface(inputs, cfg, 0, 16, {"ice": stroke})
        np.testing.assert_array_equal(painted["land"], masks["land"])
        self.assertGreater(float(color[5,4].min()), .75)
        self.assertEqual(int(np.any(color != original, axis=2).sum()), 1)
        # Shader results must not depend on the stripe boundaries.
        np.testing.assert_array_equal(surface(inputs, cfg, 4, 9, {})[1], deep[4:9])


@unittest.skipUnless((OUT / "bake.json").exists(), "Run generate.py to test the full bake")
class OutputTests(unittest.TestCase):
    def test_formats_and_tiers(self):
        for key in generate.CHANNELS:
            im = generate.read_master(OUT, key, 8192)
            if key == "normal":
                n = im[::7,::7].astype(np.float32)/32767.5 - 1
                np.testing.assert_allclose(np.linalg.norm(n, axis=2), 1, atol=3e-5)
            del im
        for key in MASKS:
            with Image.open(OUT / "masks" / (key + ".png")) as mask:
                self.assertEqual((mask.size, mask.mode), ((8192,4096), "L"))
        for tier, widths in generate.TIERS.items():
            for kind, width in zip(generate.CHANNELS, widths):
                name = f"earth_{kind}_{width//1024}k_1.jpg"
                with Image.open(OUT / "textures" / tier / name) as im:
                    self.assertEqual(im.size, (width, width//2))
                    self.assertEqual(im.mode, "L" if kind == "roughness" else "RGB")
                    im.verify()

    def test_protected_coastline(self):
        land = cv2.imread(str(OUT / "masks/land.png"), 0)
        reference = WORK / "blender_edits/sealevel/earth_sealevel_mask_8k_1.png"
        expected = cv2.imread(str(reference), 0) if reference.exists() else (earth.load_dem(8192)>0)*255
        np.testing.assert_array_equal(land, expected)

    def test_geographical_landmarks(self):
        if json.loads((OUT / "bake.json").read_text())["overrides"]:
            self.skipTest("Manual corrections may change the landmark colors")
        def xy(lat, lon):
            return round((90-lat)*8192/360), round((180+lon)*8192/360)
        for mask, a, b in [("ice",-80,-40), ("ice",73,-40), ("sea_ice",89,0),
                            ("lake",47.7,-87), ("vegetation",0,18), ("aridity",24,22)]:
            m = cv2.imread(str(OUT / f"masks/{mask}.png"), 0)
            self.assertGreater(int(m[xy(a,b)]), 180, mask)
        colors = generate.read_master(OUT, "diffuse", 8192)
        desert = colors[xy(24,22)]
        forest = colors[xy(0,18)]
        self.assertGreater(desert[0], desert[1])
        self.assertGreater(forest[1], forest[0])
        self.assertGreater(int(desert[0]), 2*int(forest[0]))
        self.assertLess(int(colors[xy(0,-145)].max()), 18000)


if __name__ == "__main__":
    unittest.main()
