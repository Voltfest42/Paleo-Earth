"""Climate, sampling and output checks for the seven unedited study frames."""
import json
import unittest

import cv2
import numpy as np
from PIL import Image

import generate
from materials import MASKS, terrain_noise
import paleoland
from reference_data import WORK
from samples import AGES, OUTPUT


class ReconstructionTests(unittest.TestCase):
    def test_texture_wrap_multiple_tiles(self):
        # At the equator and near the prime meridian, the x projection
        # dominates. Coordinates span many tiles in both directions.
        lon = np.arcsin(np.array([-93, -28, 27, 92], np.float32) / 6371)
        lat = np.zeros((1, 1), np.float32)
        tile = np.broadcast_to(np.arange(13, dtype=np.float32), (13, 13)).copy()
        expected = np.array([[11, 11, 1, 1]])
        np.testing.assert_allclose(terrain_noise(tile, lat, lon, 1), expected, atol=.001)

    @unittest.skipUnless(paleoland.RAIN.is_file(), "Precipitation archive unavailable")
    def test_rain_has_full_coverage(self):
        for age in AGES:
            rain = paleoland.precipitation(age)
            self.assertEqual(rain.shape, (181, 360))
            self.assertTrue(np.all(np.isfinite(rain)))
            self.assertGreater(float(rain.max()), 2)


class OutputTests(unittest.TestCase):
    def test_staged_samples(self):
        if not (OUTPUT / "50Ma/bake.json").is_file():
            self.skipTest("Run samples.py for the full set of output checks")
        for age in AGES:
            with self.subTest(age=age):
                directory = OUTPUT / f"{age}Ma"
                frame = age // 5 + 1
                record = json.loads((directory / "bake.json").read_text())
                self.assertEqual((record["frame"], record["age_ma"]), (frame, age))
                for i, key in enumerate(generate.CHANNELS):
                    arr = generate.read_master(directory, key, 8192)
                    if key == "normal":
                        n = arr[::5, ::5].astype(np.float32) / 32767.5 - 1
                        np.testing.assert_allclose(np.linalg.norm(n, axis=2), 1, atol=3e-5)
                    del arr
                    for tier, widths in generate.TIERS.items():
                        w = widths[i]
                        path = directory / "textures" / tier / f"earth_{key}_{w//1024}k_{frame}.jpg"
                        with Image.open(path) as im:
                            self.assertEqual(im.size, (w, w // 2))
                            self.assertEqual(im.mode, "L" if key == "roughness" else "RGB")
                            im.load()
                for key in MASKS:
                    with Image.open(directory / f"masks/{key}.png") as im:
                        self.assertEqual((im.size, im.mode), ((8192, 4096), "L"))
                def mask(name):
                    return cv2.imread(str(directory / f"masks/{name}.png"), 0)
                expected = WORK / f"blender_edits/sealevel/earth_sealevel_mask_8k_{frame}.png"
                land = mask("land")
                np.testing.assert_array_equal(land, cv2.imread(str(expected), 0))
                if record["overrides"]:
                    continue
                ice = mask("ice")
                if age in paleoland.SHEETS:
                    self.assertGreater(np.count_nonzero((ice > 200) & (land == 0)), 10000)
                    self.assertEqual(int(ice[:2048].max()), 0)
                    self.assertGreater(ice[-1].mean(), 250)
                else:
                    self.assertEqual(int(ice.max()), 0)
                self.assertEqual(int(mask("sea_ice")[land > 0].max()), 0)
                self.assertEqual(bool(mask("vegetation").any()), age < 445)
                if age == 250:
                    self.assertGreater(np.mean(mask("aridity")[land > 0] > 170), .20)


if __name__ == "__main__":
    unittest.main()
