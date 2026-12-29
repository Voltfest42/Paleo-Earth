"""Offline checks for dated grids and shelf, ice and satellite masks."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from netCDF4 import Dataset
import numpy as np

import recent
import recent_schedule
import recent_sources as src
from build_recent import measure


class InputTests(TestCase):
    def test_schedule(self):
        self.assertEqual(len(recent.AGES), 48)
        self.assertEqual(set(src.ICE), set(map(recent.ice_name, recent.AGES)))
        self.assertEqual(recent.bracket(21000, recent.AGES), (21000, 21000, 0))
        self.assertEqual(recent.bracket(21500, recent.AGES), (21000, 22000, .5))
        self.assertEqual(recent.sea_level(0), 0.)
        self.assertAlmostEqual(recent.sea_level(21000), -120.01)
        self.assertTrue(-120.01 < recent.sea_level(9500) < 0.)
        self.assertAlmostEqual(recent.sea_level(26000), -122.4)
        self.assertAlmostEqual(recent.sea_level(26500), -120.34)
        self.assertAlmostEqual(recent.sea_level(100000), -19.49)
        with self.assertRaises(ValueError):
            recent.bracket(27000, recent.AGES)  # Optional PMIP inputs stop at 26 ka.
        with self.assertRaises(ValueError):
            recent.sea_level(2580001)
        # Both entry points must reject invalid dates before reading any grids.
        run = object.__new__(recent.Reconstruction)
        for bad in (-1, 2580001, .021, True):
            with self.assertRaises(ValueError):
                run.at(bad)
            with self.assertRaises(ValueError):
                run.geography(bad)

    def test_pleistocene_drivers(self):
        for age, expected in [(101000,-17.72), (120000,2.68), (140000,-118.88),
                              (798000,-92.37), (799000,-100.55), (2580000,.009)]:
            self.assertAlmostEqual(recent.sea_level(age), expected)
        self.assertAlmostEqual(recent.sea_level(798500), (-92.37-100.55)/2)
        self.assertEqual(recent.analogue_dates(120000), (120000,120000))
        self.assertGreater(recent.analogue_dates(140000)[0], recent.analogue_dates(125000)[0])
        self.assertAlmostEqual(recent.drivers(21000)[3], 122.82)
        for age in range(121000, 2580001, 1000):
            self.assertTrue(all(0 <= y <= 21000 for y in recent.analogue_dates(age)))

    def test_regional_ice_weights(self):
        east, west = recent.sectors(360)
        self.assertTrue(np.all((east >= 0) & (west >= 0) & (east+west <= 1)))
        self.assertTrue(np.all(east[60:]+west[60:] == 0))
        self.assertLess(float(np.max(np.abs(west[:,0]-west[:,-1]))), .1)
        result = recent.IceAnalogues.combine(lambda v: np.full_like(east, v), (1,2,3))
        self.assertEqual(result[30,195], 1)  # Scandinavia
        self.assertEqual(result[30,90], 2)   # Canada
        self.assertEqual(result[170,90], 3)  # Antarctica

    def test_lon_shift_north_up_and_time_order(self):
        with Dataset("test", "w", diskless=True, persist=False) as ds:
            for name, axis in (("time", [-120000, -2000, 0]), ("lat", [-45,45]),
                               ("lon", [45,135,225,315])):
                ds.createDimension(name, len(axis))
                ds.createVariable(name, "f8", (name,))[:] = axis
            data = ds.createVariable("bio1", "f4", ("time", "lat", "lon"))
            data[:] = np.tile(np.arange(8, dtype=np.float32).reshape(2,4), (3,1,1))
            ds["time"].units = "years since present"
            self.assertEqual(recent.climate_time(ds, "bio1"), {0:2, 2000:1, 120000:0})
            np.testing.assert_array_equal(recent.grid(ds, "bio1", 1), [[6,7,4,5],[2,3,0,1]])
            ds["lon"][:] = [0,90,180,270]
            np.testing.assert_array_equal(recent.grid(ds, "bio1", 1)[0], [6.5,5.5,4.5,5.5])
            ds["time"].units = "index"
            with self.assertRaises(ValueError):
                recent.climate_time(ds, "bio1")

    def test_dateline_and_inland_water(self):
        bed = np.ones((8,16), np.float32)
        bed[:,:5] = bed[4,-1] = bed[6,10] = -1.
        fixed = recent.enclosed_basins(bed)
        self.assertTrue(fixed[6,10])
        self.assertEqual(fixed.sum(), 1)
        dist = recent.margin(bed < 0)
        self.assertLess(dist[4,-2], 0)
        self.assertEqual(dist[4,-2], dist[4,5])
        self.assertGreater(dist[4,-1], 0)

    def test_relative_sea_level_once(self):
        bed = np.full((16,32), -90., np.float32)
        none = np.zeros_like(bed, bool)
        present = (bed, bed, none, none)
        ice = none.copy()
        ice[2:4, 10:14] = True
        land = ice.copy()
        land[2,10] = False
        past = (bed + 120, bed + 600, land, ice)
        relief, cap, height = recent.pmip_terrain(bed, present, past)
        self.assertAlmostEqual(float(relief[6,6]), 30., places=4)
        self.assertLess(relief[2,10], 0)
        self.assertTrue(cap[2,10])
        self.assertEqual(height[3,10], 510)
        self.assertEqual(relief[3,10], 510)
        self.assertEqual(height[5,5], 0)

    def test_resume_rejects_bad_range_and_reuses_partial(self):
        class Response(BytesIO):
            status = 206
            headers = {"Content-Range": "bytes 3-9/10"}

        with TemporaryDirectory() as tmp, patch.object(src, "ROOT", Path(tmp)), \
                patch.object(src, "BED_BYTES", 10), patch("builtins.print"):
            file = Path(tmp) / src.ETOPO
            partial = file.with_suffix(".nc.part")
            partial.write_bytes(b"CDF0")
            with patch.object(src.urllib.request, "urlopen", return_value=Response(b"4")):
                with self.assertRaises(ValueError):
                    src.resume_bed()
            self.assertEqual(partial.read_bytes(), b"CDF0")
            answer = Response(b"123456")
            answer.headers = {"Content-Range": "bytes 4-9/10"}
            with patch.object(src.urllib.request, "urlopen", return_value=answer):
                src.resume_bed()
            self.assertEqual(file.read_bytes(), b"CDF0123456")

    def test_retries_503(self):
        error = src.urllib.error.HTTPError("https://example.org", 503, "Unavailable", {}, BytesIO())
        self.addCleanup(error.close)
        with TemporaryDirectory() as tmp, patch.object(src, "ROOT", Path(tmp)), \
                patch.object(src, "static_bed", side_effect=error), \
                patch.object(src, "resume_bed", side_effect=[error, None]) as fetch, \
                patch.object(src.time, "sleep"), patch("builtins.print"):
            src.terrain()
            self.assertEqual(fetch.call_count, 2)

    @skipUnless((src.ROOT / src.THICK).exists(), "Optional Toronto data")
    def test_native_ice(self):
        ice = recent.Thickness()
        self.assertEqual(len(ice.dates), 121)
        self.assertEqual((ice.dates[0], ice.dates[-1]), (0,120000))
        self.assertEqual(ice.dates[71:], list(recent.OLDER_DATES))
        analogue = recent.IceAnalogues(ice)
        self.assertEqual(analogue.dates_for(120000), (120000,)*3)
        eas, nam, other = analogue.dates_for(140000)
        self.assertTrue(0 < nam < eas <= 21000)
        self.assertEqual(other, recent.analogue_dates(140000)[1])
        self.assertEqual(recent_schedule.schedule(ice.dates)["yearsBP"], recent_schedule.recent_years())
        np.testing.assert_allclose(ice.at(33000), (ice.at(32000)+ice.at(34000))/2)
        self.assertGreater(ice.at(64000).sum(), ice.at(100000).sum())
        np.testing.assert_allclose(ice.at(125), (ice.at(0)+ice.at(250))/2)
        self.assertGreater(ice.at(21000).sum(), ice.at(0).sum())

    @skipUnless((src.ROOT / src.BIO).exists(), "Optional Beyer data")
    def test_beyer_registration(self):
        with Dataset(src.ROOT / src.BIO) as ds:
            dates = recent.climate_time(ds, "biome")
            self.assertEqual(sum(y <= 26000 for y in dates), 25)
            self.assertEqual(sum(y <= 100000 for y in dates), 62)
            self.assertEqual(sum(y <= 120000 for y in dates), 72)
            self.assertEqual(recent.bracket(27000, sorted(dates)), (26000,28000,.5))
            self.assertIn(100000, dates)
            field = recent.grid(ds, "biome", dates[21000], missing=True)
            self.assertEqual(field.shape, (360,720))
            self.assertTrue(np.isnan(field[-60:]).all())
            self.assertEqual(field[60,390], 28)  # central Sweden
            self.assertNotEqual(field[180,396], 28)  # central Africa

    def test_area_weights(self):
        mask = np.ones((90,180), bool)
        fields = dict.fromkeys(("land","ice","floating_ice","new_land"), mask)
        area = measure(0, fields)["ice_km2"]
        self.assertTrue(510e6 < area < 511e6)

    def test_existing_land_excludes_ice_and_shelves_from_satellite(self):
        run = recent.Reconstruction.__new__(recent.Reconstruction)
        run.ice_source = "beyer"
        run.bed = np.array([[10, 5, -1, 25, -50, 5]], np.float32)
        run.enclosed = np.zeros_like(run.bed, bool)
        run.project_land = run.modern_land = run.bed > 0
        modern = np.array([[0,1,0,0,0,0]], bool)
        cap = np.array([[0,0,0,1,1,0]], bool)
        run.regional = Mock(modern=modern)
        run.regional.terrain.return_value = (run.bed+10, cap, cap.astype(np.float32))
        run.climate = Mock()
        run.climate.at.return_value = (0, 0, False)
        maps = run.at(11700)
        np.testing.assert_array_equal(maps["satellite_support"], [[1,0,0,0,0,1]])
        np.testing.assert_array_equal(maps["new_land"], [[0,0,1,0,0,0]])
        np.testing.assert_array_equal(maps["floating_ice"], [[0,0,0,0,1,0]])

    def test_climate_anomalies_and_shelf_values(self):
        run = recent.Climate.__new__(recent.Climate)
        today = np.full((2,4), 10, np.float32)
        run.today = (today, today)
        run.series = dict.fromkeys(("bio1","bio12"), (None, None, [0,1000,2000]))
        def read(code, age):
            field = today + 5 + age/1000
            if age == 0:
                field[0,0] = np.nan
            field[0,1] = np.nan
            return field
        run.read = read
        temp, rain, valid = run.at(1500)
        np.testing.assert_array_equal(temp, rain)
        self.assertAlmostEqual(temp[0,0], 16.5)
        self.assertAlmostEqual(temp[1,2], 11.5)
        self.assertTrue(valid[0,0])
        self.assertFalse(valid[0,1])

    def test_growth_covers_modern_channels_only_within_the_margin(self):
        run = recent.RegionalIce.__new__(recent.RegionalIce)
        run.dates = [0, 1000]
        run.width = 360
        bed = np.full((180,360), -50., np.float32)
        run.modern = np.zeros_like(bed, bool)
        run.height = np.zeros_like(bed)
        run.base = np.ones_like(bed)
        run.base[:,180:] = -1
        run._margin = lambda year: run.base
        run.thickness = Mock()
        run.thickness.at.side_effect = lambda age: np.full_like(bed, 25 + age*.25)
        np.testing.assert_array_equal(run.terrain(bed, 0)[1], run.modern)
        z, ice, _ = run.terrain(bed, 1000)
        np.testing.assert_array_equal(ice, run.base > 0)
        np.testing.assert_array_equal(z > 0, ice)
