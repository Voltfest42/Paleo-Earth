"""Check the two climate palettes, source registration and coastline rendering."""
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from climate_maps import DAYS, PALETTES, coastline, fields, render


class ClimateMapTests(TestCase):
    def test_values_match_both_scales(self):
        for palette in PALETTES.values():
            stops = palette["stops"]
            for value, land, sea in stops:
                values = np.full((4, 8), value, np.float32)
                coverage = np.zeros_like(values, np.uint8)
                coverage[:, :4] = 255
                rgb = render(values, False, stops, coverage, np.zeros_like(coverage))
                for x, color in [(1, land), (6, sea)]:
                    np.testing.assert_allclose(rgb[2, x], list(bytes.fromhex(color[1:])), atol=1)
                self.assertFalse(np.array_equal(rgb[2, 1], rgb[2, 6]))

    def test_coasts_wrap_only_across_longitude(self):
        land = np.zeros((8, 16), np.uint8)
        land[0:2, 0:2] = 255
        land[4:6, 8] = 255
        coverage, edge = coastline(land, 8)
        self.assertEqual(coverage[2, 4], 128)
        self.assertEqual(edge[0, -1], 255)
        self.assertEqual(edge[-1, 0], 0)
        self.assertEqual(edge[1, 2], 0)

    @patch("climate_maps.precipitation")
    @patch("climate_maps.temperature")
    def test_interpolated_temperature_does_not_change_rain(self, temp, rain):
        rain.return_value = np.full((3, 4), 2.5, np.float32)
        temp.side_effect = lambda path: np.full((3, 4), int(path.name[:3]), np.float32)
        for age in (65, 455, 535):
            temp.reset_mock()
            data = fields(age)
            self.assertEqual([int(call.args[0].name[:3]) for call in temp.call_args_list], [age-5, age+5])
            np.testing.assert_array_equal(data["temperature"][0], age)
            rain.assert_called_with(age)
            self.assertIs(data["rainfall"][0], rain.return_value)
            self.assertTrue(data["rainfall"][1])

    @patch("climate_maps.climate")
    @patch("climate_maps.temperature")
    def test_modern_units_and_cell_centres(self, temp, climate):
        temp.return_value = np.zeros((3, 4), np.float32)
        climate.return_value = (None, np.full((2, 4), 3 * DAYS.sum(), np.float32), None)
        data = fields(0)
        np.testing.assert_allclose(data["rainfall"][0], 3)
        self.assertFalse(data["rainfall"][1])
        self.assertTrue(data["temperature"][1])
