"""Verify the shipped highlights independently of the offline 8K masters."""
import json
from unittest import TestCase

import cv2
import numpy as np

from regional_footprints import ROOT, BERING
from recent_schedule import recent_years


class BeringTests(TestCase):
    def test_registered_shores(self):
        events = json.loads((ROOT / "data/regional-events.json").read_text(encoding="utf-8"))
        view = next(event for event in events if event["id"] == "bering")["views"][0]
        left, top = view["origin"]
        width = view["gridWidth"]
        deep = "000.021ma"
        expected = {f"{y}bp" for y in recent_years() if 10000 <= y <= 21000} | {deep}
        self.assertCountEqual([s["frames"][0] for s in view["masks"]], expected)
        areas = {}
        for spec in view["masks"]:
            frame, = spec["frames"]
            self.assertEqual(spec["file"], f"shelf_{frame}.png")
            field = cv2.imread(str(BERING / spec["file"]), cv2.IMREAD_UNCHANGED)
            self.assertEqual(field.shape, (640, 1280))
            self.assertEqual(field.dtype, np.uint8)
            self.assertFalse(field[[0, -1]].any() or field[:, [0, -1]].any())
            mask = (field >= 128).astype(np.uint8)
            areas[frame] = mask.sum()
            parts, labels = cv2.connectedComponents(mask)

            def at(grid, lon, lat):
                x = (int((lon + 180) * width / 360) - left) % width
                y = int((90 - lat) * width / 360) - top
                scale = mask.shape[1] // grid.shape[1]
                return grid[y // scale, x // scale]

            # Independently check the shipped 2K continent IDs for this map.
            folder = "deep_time" if frame == deep else "recent"
            path = ROOT / f"textures/continents_color_id/{folder}/medium/earth_continent_id_2k_{frame}.png"
            ids = cv2.imread(str(path))
            columns = (left // 4 + np.arange(320)) % ids.shape[1]
            land = np.any(ids[top//4:top//4+160, columns], axis=2).astype(np.uint8)
            self.assertGreater(land[mask[2::4, 2::4] > 0].mean(), .99, frame)
            _, shores = cv2.connectedComponents(land)
            split = at(shores, 175, 65) != at(shores, -160, 65)
            self.assertEqual(split, frame != deep and int(frame[:-2]) <= 11500, frame)
            self.assertEqual(parts - 1, 2 if split else 1, frame)
            if split:
                # Both shores are selectable and the water gap isn't.
                self.assertEqual({at(labels, -172, 65.5), at(labels, -166, 65.5)}, {1, 2}, frame)
                self.assertFalse(at(mask, -169, 65.7), frame)
            if frame in (deep, "21000bp"):
                for point in [(-169, 65.7), (179.95, 64), (-179.95, 64)]:
                    self.assertTrue(at(mask, *point), (frame, point))
            for point in [(-160, 65), (175, 65), (-170, 55), (-170, 75)]:
                self.assertFalse(at(mask, *point), (frame, point))
        self.assertNotEqual(areas[deep], areas["21000bp"])
        sizes = [areas[key] for key in sorted(expected - {deep})]
        self.assertTrue(all(a < b for a, b in zip(sizes, sizes[1:])))
