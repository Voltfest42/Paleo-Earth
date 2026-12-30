"""Checks for the irregular schedule, glacial grid registration and LGM shorelines."""
from unittest import TestCase, skipUnless

import numpy as np
from netCDF4 import Dataset

import lgm
from frames import AGES, BASE_AGES, FRAMES, frame_id, parse_age, schedule


class IrregularTests(TestCase):
    def test_schedule(self):
        self.assertEqual(tuple(a for a in AGES if not FRAMES[a].get("detailOnly"))[:6],
                         (0, .021, 5, 5.5, 6, 10))
        self.assertEqual(tuple(a for a in AGES if FRAMES[a].get("detailOnly")),
                         (5.16, 5.33, 5.34, 5.44, 5.56, 5.59, 5.8))
        self.assertEqual(BASE_AGES, (0, .021, *range(5, 541, 5)))
        for age in (.021, 5.5, 6):
            self.assertTrue(FRAMES[age]["exactOnly"])
        self.assertEqual(FRAMES[5.5]["scenario"], "messinian")
        self.assertNotIn("scenario", FRAMES[6])
        self.assertNotIn("event", FRAMES[5.5])
        self.assertEqual(frame_id(parse_age('0.021')), 110)
        self.assertEqual(str(parse_age('5.0')), '5')
        for age in range(0, 541, 5):
            self.assertEqual(frame_id(age), age // 5 + 1)

    def test_bad_rows(self):
        for change in (dict(exactOnly=False), dict(exactOnly="true"), dict(source="unknown")):
            with self.assertRaises(ValueError):
                schedule([FRAMES[0], {**FRAMES[5.5], **change}, FRAMES[540]])
        for age, index in [(.021, 2), (0, 111), (float('nan'), 111), (590, 111)]:
            with self.assertRaises(ValueError):
                schedule([FRAMES[0], dict(ma=age, index=index, source='paleodem'), FRAMES[5], FRAMES[540]])

    def test_sample(self):
        # Cell-centred, south-to-north, 0 to 360 longitude field.
        with Dataset('test.nc', mode='w', diskless=True, persist=False) as ds:
            for name, points in [('lat', [-45, 45]), ('lon', [45, 135, 225, 315])]:
                ds.createDimension(name, len(points))
                ds.createVariable(name, 'f4', (name,))[:] = points
            ds.createVariable('Topo', 'f4', ('lat', 'lon'))[:] = np.arange(8).reshape(2, 4)
            np.testing.assert_array_equal(lgm.global_field(ds, 'Topo', 4), [[6, 7, 4, 5], [2, 3, 0, 1]])
            ds['Topo'][0, 0] = np.nan
            with self.assertRaises(ValueError):
                lgm.global_field(ds, 'Topo', 4)

    def test_estimates(self):
        with np.load(lgm.ESTIMATES) as grid:
            for key in ('rain', 'anomaly'):
                self.assertEqual(grid[key].shape, (72, 144))
                self.assertTrue(np.isfinite(grid[key]).all())
            self.assertGreater(grid['rain'].min(), 0)
            self.assertLess(grid['rain'][:10].max(), 4)
            self.assertLess(grid['anomaly'][14, 36], -12)
            self.assertGreater(grid['anomaly'][36, 36], -6)

    @skipUnless(lgm.ATLAS.is_file() and lgm.DEM.is_file(), 'Needs the local terrain and atlas')
    def test_geography(self):
        z, ice = lgm.terrain(3600)
        def at(a, lat, lon):
            return a[int((90-lat)*10), int((180+lon)*10)]
        for lat, lon in [(65, -168), (53, 3), (-10, 140), (3, 108)]:
            self.assertGreater(at(z, lat, lon), 0)
        for lat, lon in [(55, -90), (63, 18), (-86, 0)]:
            self.assertGreater(at(ice, lat, lon), .6)
        self.assertLess(at(ice, 66, -168), .2)
        self.assertLess(at(z, 0, -150), -1000)
