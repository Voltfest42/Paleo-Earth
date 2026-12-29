"""Small synthetic maps exercise the recent-past materials without downloads."""
from unittest import TestCase
import numpy as np

import build_recent_surfaces as build
import generate
import materials
import recent_surface as rs


class RecentSurfaceTests(TestCase):
    def test_dates_are_private_and_use_integer_years(self):
        for age in [-1, 2580001, .021, True]:
            with self.assertRaises(ValueError):
                build.key(age)
        self.assertEqual(build.key(21000), "21000bp")
        self.assertEqual(build.key(250), "00250bp")
        self.assertEqual(build.key(100000), "100000bp")
        self.assertEqual(build.key(2580000), "2580000bp")
        self.assertEqual(build.tiers(2048), ["medium", "low"])
        self.assertEqual(build.tiers(8192), ["high", "medium", "low"])

    def test_time_and_local_response(self):
        self.assertEqual(rs.retention(0, 0), 1)
        self.assertEqual(rs.retention(100000, 0), 0)
        stable = [rs.retention(age, 0.) for age in build.AGES if age <= 100000]
        self.assertTrue(all(rs.retention(age, 0.) == 0 for age in build.AGES if age > 100000))
        self.assertTrue(np.all(np.diff(stable) < 0))
        changed = rs.retention(9000, np.linspace(0,1,80))
        self.assertTrue(np.all(np.diff(changed) < 0))
        self.assertGreaterEqual(changed.min(), 0)
        self.assertLess(rs.retention(1000, 1.), rs.retention(26000, 0.))

    def test_no_modern_colour_on_exposed_or_deglaciated_land(self):
        land = np.ones((24,48), bool)
        ice = np.zeros_like(land)
        ice[:5] = True
        land[6:9] = False
        support = land & ~ice
        support[:, 0] = False
        support[-4:] = False
        d = dict(ice=ice, land=land, satellite_support=support)
        photo, edge = rs.photo_support(d, ice)
        self.assertFalse(photo[~support].any())
        self.assertFalse(edge.any())
        self.assertAlmostEqual(photo[15,20], 1)
        self.assertLess(photo[15,-1], photo[15,-3])
        self.assertAlmostEqual(photo[15,-1], photo[15,1], places=5)

    def test_continuous_biome_cover_with_missing_and_ice_cells(self):
        classes = np.full((24,48), np.nan, np.float32)
        classes[:, :10] = 28
        classes[:,12:22] = 1
        classes[:,26:36] = 21
        npp = np.where(classes == 1, 1500., 0.).astype(np.float32)
        cover, known = rs.cover_fields(classes, npp)
        self.assertTrue(np.isfinite(cover).all())
        self.assertLess(cover[4,31], .05)
        self.assertGreater(cover[4,17], .95)
        self.assertEqual(known[4,4], 0.)
        self.assertEqual(known[4,43], 0.)

    def test_coastal_glaciers_and_annual_sea_ice(self):
        grid = np.zeros((180,360), np.float32)
        grid[:20] = 1
        self.assertIs(rs.pack_ice(grid, 0), grid)
        pack = rs.pack_ice(grid, 120)
        self.assertTrue((pack >= grid).all())
        self.assertGreater(pack.sum(), grid.sum())
        self.assertFalse(pack[60:].any())
        bed = np.full_like(grid, 2100)
        ice = np.ones_like(grid, bool)
        modern = np.zeros_like(ice)
        modern[:,60:90] = True
        floating = np.zeros_like(ice)
        floating[-20:] = True
        bed[floating] = -300.
        cover = rs.mountain_ice(dict(ice=ice, floating_ice=floating), bed, modern, grid*600, 120)
        self.assertTrue((cover[modern|floating] == 1).all())
        self.assertTrue((cover[:20] == 1).all())
        self.assertLess(cover[90,140], .5)

    def test_stripes_overrides_and_water(self):
        w = 128
        shape = (w//2,w)
        ones = np.ones(shape,np.float32)
        zero = ones*0
        z = ones*120
        z[:, :30] = -4000
        ice = zero.copy()
        ice[:12, 14:45] = 1
        eligible = (z > 0) & (ice == 0)
        eligible[:,40:60] = False
        fields = dict(years=6000, age=.006, dem=z, height=ones*140,
                      glacier=ice, ice_cover=ones, bare=(ice == 0), lake=zero,
                      eligible=eligible, photo=eligible, near_ice=zero,
                      ecology=(ones*.48,ones,ones*.45), land_shader=rs.recent_land,
                      modern=dict(land_color=np.full((*shape,3),130,np.uint8),
                                  snow=zero, climate=(ones*18,ones*800), detail=zero),
                      climate=(ones*16,ones*720,zero), temp_nodes=False, rain_nodes=False,
                      detail=np.zeros((*shape,3),np.int8), noise=materials.noise_source(1024))
        class FlatDetail:
            def sample(self, above, start):
                return [np.zeros_like(above)]*5
        fields["land_detail"] = FlatDetail()
        def shade(start, end):
            return materials.surface(fields, generate.read_settings(), start, end,
                                     {"satellite":ones[start:end]})
        masks, rgb, normals, rough = shade(0,w//2)
        np.testing.assert_array_equal(masks["satellite"], eligible)
        np.testing.assert_array_equal(masks["ice_cover"], ice)
        self.assertGreater(rough[4,18], .6)
        self.assertLess(rough[40,18], .1)
        self.assertGreater(np.mean(rgb[4,18]), .7)
        self.assertLess(np.mean(rgb[40,18]), .15)
        np.testing.assert_allclose(np.linalg.norm(normals,axis=-1),1.,atol=1e-5)
        for start,end in [(0,13),(13,w//2)]:
            parts = shade(start,end)
            for original,partial in zip((rgb,normals,rough),parts[1:]):
                np.testing.assert_allclose(original[start:end], partial, atol=1e-5)
            for name in masks:
                np.testing.assert_allclose(masks[name][start:end], parts[0][name],atol=1e-5)
