"""Tests for the Last 6 Ma climate series, independent of the 8K bakes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

import numpy as np

import build_pliocene as p
from recent_schedule import PLIOCENE_BP, pliocene_years, recent_years
from texture_layout import pliocene_files


class PlioceneTests(TestCase):
    def test_schedule_and_layout(self):
        dates = pliocene_years()
        self.assertEqual(dates, PLIOCENE_BP)
        self.assertEqual(recent_years()[-1], 2580000)
        self.assertFalse(set(dates).intersection(recent_years()))
        for y in dates:
            paths = dict(pliocene_files(y))
            self.assertEqual(len(paths), 15)
            self.assertTrue(all(path.endswith(f"_{y}bp.jpg") and "/recent/" in path for path in paths))
            self.assertEqual({name.split("/")[1] for name in paths}, {"surface", "temperature", "rainfall"})

    def test_bad_dates(self):
        with TemporaryDirectory() as folder:
            manifest = Path(folder) / "dates.json"
            for dates in [[], [2580000], [2600001], [True], [5000000], [5500000],
                          [2700000, 2600000], [2700000, 2700000]]:
                manifest.write_text(json.dumps({"plioceneBP": dates}))
                with self.assertRaises(ValueError):
                    pliocene_years(manifest)
        for year in [2580000, 2590001, 5.5, 5500000]:
            with self.assertRaises(ValueError):
                p.climate(year)

    def test_missing_ocean_and_seam(self):
        values = np.full((180, 360), np.nan, np.float32)
        base = np.full_like(values, 5)
        values[80:90, :10] = 15
        mixed = p.blend_land(values, base, 1)
        self.assertTrue(np.isfinite(mixed).all())
        self.assertAlmostEqual(mixed[85, 5], 15, places=4)
        self.assertGreater(mixed[85, -1], 5)
        self.assertEqual(mixed[85, 180], 5)
        np.testing.assert_array_equal(p.blend_land(values, base, 0), base)
        self.assertAlmostEqual(p.blend_land(values, base, .5)[85, 5], 10, places=4)

    @skipUnless(all((p.SOURCES / f"pliocene/{name}.nc").is_file() for name in p.INPUTS),
                "PALEO-PGEM source grids unavailable")
    def test_registration_units_and_signal(self):
        cold = p.snapshot("bio1", 3310000)
        warm = p.snapshot("bio1", 3200000)
        rain = p.snapshot("bio12", 3200000)
        self.assertEqual(warm.shape, (180, 360))
        self.assertTrue(np.isnan(warm[:6]).all() and np.isnan(warm[155:]).all())
        self.assertGreater(np.nanmean(warm - cold), 1)
        self.assertTrue(1 < np.nanmean(rain) < 5)
        self.assertTrue(15 < np.nanmax(rain) < 60)
