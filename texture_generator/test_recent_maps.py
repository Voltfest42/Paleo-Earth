"""Checks for the recent thematic maps, including builds without offline data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

import numpy as np

from build_recent_maps import check_inputs
from build_recent_gauges import CO2, carbon_dioxide, global_mean
import climate_maps
import recent
from recent_climate import global_weight, land_field
from recent_schedule import DIRECT_END, MANIFEST, map_years, recent_years, schedule


class GaugeTests(TestCase):
    def test_area_weight_and_mixed_coast(self):
        land = np.full((3, 2), 20.)
        ocean = np.zeros_like(land)
        mask = np.zeros((6, 4), dtype=np.uint8)
        # Equatorial row covers half the globe, and half its pixels are land.
        mask[2:4, ::2] = 255
        self.assertAlmostEqual(global_mean(land, ocean, mask), 5, delta=.03)
        mask[:2] = 255
        self.assertAlmostEqual(global_mean(land, ocean, mask), 10, delta=.03)

    def test_gas_age_interpolation_and_coverage(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ice.txt"
            columns = "# Metadata\nage_gas_calBP co2_ppm co2_1s_ppm\n"
            path.write_text(columns + "-5 310 1\n205 268 1\n800000 200 1\n")
            samples = dict(carbon_dioxide(path))
            self.assertNotIn(0, samples)
            self.assertEqual(samples[100], 289)
            self.assertEqual(samples[800000], 200)
            for rows in ("0 310 1\n799999 200 1\n", "0 310 1\n0 280 1\n800000 200 1\n"):
                path.write_text(columns + rows)
                with self.assertRaises(ValueError):
                    carbon_dioxide(path)

    @skipUnless(CO2.is_file(), "Offline NOAA composite unavailable")
    def test_ice_core_samples(self):
        gauges = json.loads(MANIFEST.with_name("recent-gauges.json").read_bytes())
        self.assertEqual(carbon_dioxide(CO2), gauges["co2Ppm"])


class SamplingTests(TestCase):
    def test_map_dates(self):
        dates = map_years()
        self.assertEqual(dates["temperature"], dates["rainfall"])
        climate = dates["temperature"]
        terrain = dates["topography"]
        self.assertEqual([y for y in climate if y <= DIRECT_END],
                         [*range(0, 22000, 1000), *range(22000, 120001, 2000)])
        self.assertEqual([y for y in terrain if y % 1000], list(range(8500, 18000, 1000)))
        self.assertTrue(set(climate) <= set(terrain) <= set(recent_years()))
        self.assertEqual([y for y in terrain if y > DIRECT_END],
                         [y for y in climate if y > DIRECT_END])

    def test_rejects_dates_without_continents(self):
        data = json.loads(MANIFEST.read_bytes())
        data["climateBP"].insert(1, 399)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                map_years(path)

    def test_source_revisions(self):
        report = {"years_bp": 21000, "sha256": {"bed": "v1"}}
        inputs = {"bed": "v1", recent.SEA_EXTENSION.name: "v2"}
        check_inputs(report, inputs)
        with self.assertRaises(ValueError):
            check_inputs(report, {"bed": "v3"})
        with self.assertRaises(ValueError):
            check_inputs(report, {"unknown": "v1"})
        report["years_bp"] = 30000
        with self.assertRaises(ValueError):
            check_inputs(report, inputs)

    @skipUnless((recent.ROOT / recent.THICK).exists(), "Optional Toronto grids")
    def test_rebuild_map_manifest(self):
        self.assertEqual(schedule(recent.Thickness().dates), json.loads(MANIFEST.read_bytes()))


class ClimateTests(TestCase):
    def test_background_extremes(self):
        self.assertEqual(global_weight(0), 0)
        self.assertEqual(global_weight(21000), 1)
        self.assertTrue(0 < global_weight(9500) < 1)
        self.assertEqual(global_weight(120000), 0)
        self.assertEqual(global_weight(26000), 1)

    def test_dated_fields_and_ice(self):
        land = np.full((16, 32), 8, np.float32)
        ice = np.zeros_like(land)
        ice[2:4] = 1
        left = land.copy()
        left[8:] = np.nan
        out = land_field(left, land*2, .25, -land, ice)
        self.assertTrue(np.isfinite(out).all())
        np.testing.assert_allclose(out[:2], 10)
        np.testing.assert_allclose(out[2:4], -8)
        np.testing.assert_allclose(land_field(left, left, 0, -land, ice)[-1], -8)
        np.testing.assert_allclose(land_field(left, land, 1, -land, ice)[-1], 8)

    def test_ocean_palette_is_independent(self):
        land = np.ones((16, 32), np.float32)
        coverage = np.zeros(land.shape, np.uint8)
        coverage[:, :16] = 255
        stops = [(0, "#000000", "#123456"), (1, "#abcdef", "#ffffff")]
        image = climate_maps.render(land, False, stops, coverage, np.zeros_like(coverage),
                                    ocean_field=np.zeros_like(land))
        self.assertTrue(np.all(image[:, :16] == [171,205,239]))
        self.assertTrue(np.all(image[:, 16:] == [18,52,86]))
