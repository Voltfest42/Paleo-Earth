"""Public age labels must stay independent of private source IDs."""
from pathlib import Path
from unittest import TestCase

from build_reconstruction import candidate_path
from frames import FRAMES, frame_id, frame_key, texture_key
from texture_layout import frame_files, staged_surfaces, texture_layout


class TexturePaths(TestCase):
    def test_age_labels(self):
        for age, expected in [(0, "000ma"), (.021, "000.021ma"), (5, "005ma"),
                              (5.5, "005.5ma"), (5.59, "5590000bp"), (6, "006ma"),
                              (65, "065ma"), (251, "251ma"), (252, "252ma")]:
            self.assertEqual(frame_key(age), expected)
        self.assertEqual(texture_key({"ma": 66.0, "index": 999}), "066ma")
        self.assertEqual(texture_key({"ma": 201.3}), "201.3ma")
        with self.assertRaisesRegex(ValueError, "Duplicate texture"):
            texture_layout([FRAMES[5], FRAMES[5]])

    def test_public_layout_and_private_sources(self):
        layout = texture_layout()
        for age, row in FRAMES.items():
            group = "recent" if row.get("detailOnly") else "deep_time"
            key = frame_key(age)
            assets = dict(frame_files(key))
            self.assertEqual(len(assets), 23)
            self.assertEqual(sum("/borders/" in path for path in assets), 3)
            for path, spec in assets.items():
                self.assertEqual(layout[path], spec)
                self.assertEqual(path.split("/")[2], group)
                self.assertTrue(Path(path).stem.endswith("_" + key))
                if row["source"] == "gplates":
                    private = candidate_path(Path(__file__).parent, path, frame_id(age))
                    self.assertTrue(Path(private).stem.endswith(f"_{frame_id(age)}"))
                    self.assertNotIn("/recent/", private)
                    self.assertNotIn("borders/deep_time/", private)
            for src, dest, spec in staged_surfaces(age):
                self.assertEqual(assets[dest], spec)
                self.assertTrue(src.endswith(f"_{frame_id(age)}.jpg"))
        for key in ("000ma", "00000bp", "000.021ma", "21000bp"):
            group = "recent" if key.endswith("bp") else "deep_time"
            self.assertIn(f"textures/surface/{group}/high/earth_diffuse_4k_{key}.jpg", layout)
