"""Tests voor hud/map_styles.py — kaartstijlen (numpy-kern, keuze, beschikbaarheid)."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hud import map_styles as MS


def _sample():
    """2×3 'kaart': links zee (blauw), rechts land (groen/bruin)."""
    sea, land = (20, 40, 120), (90, 110, 60)
    return np.array([[sea, sea, land], [sea, land, land]], dtype=np.uint8)


class MapStyleTests(unittest.TestCase):

    def test_land_mask_uses_v5_rule(self):
        m = MS.land_mask(_sample())
        self.assertEqual(m.tolist(), [[False, False, True], [False, True, True]])

    def test_classic_matches_v5_colours(self):
        out = MS.recolor(_sample(), "classic")
        self.assertEqual(tuple(out[0, 0]), (27, 58, 92))    # zee, zoals v5
        self.assertEqual(tuple(out[0, 2]), (45, 96, 128))   # land, zoals v5

    def test_contrast_draws_white_coastline(self):
        out = MS.recolor(_sample(), "contrast")
        self.assertIn((255, 255, 255), {tuple(p) for row in out for p in row})

    def test_satellite_keeps_photo(self):
        rgb = _sample()
        self.assertTrue(np.array_equal(MS.recolor(rgb, "satellite"), rgb))

    def test_relief_tint_keeps_sea_flat(self):
        gray = np.array([[0, 128, 255], [10, 200, 255]], dtype=np.uint8)
        out = MS.tint_relief(gray, MS.land_mask(_sample()))
        self.assertEqual(tuple(out[0, 0]), (22, 40, 58))
        self.assertGreater(int(out[1, 2].sum()), int(out[0, 2].sum()) - 1)

    def test_resolve_and_follow_theme(self):
        self.assertEqual(MS.resolve("dark", False, "day"), "dark")
        self.assertEqual(MS.resolve("dark", True, "day"), "light")
        self.assertEqual(MS.resolve("dark", True, "contrast"), "contrast")
        self.assertEqual(MS.resolve("bogus", False, "night"), "classic")

    def test_downloads_are_public_domain_commons_urls(self):
        self.assertEqual(set(MS.DOWNLOADS), {"night", "relief"})
        for url in MS.DOWNLOADS.values():
            self.assertTrue(url.startswith("https://upload.wikimedia.org/"))
        for st in MS.BUILT_IN:
            self.assertTrue(MS.is_available(st))


if __name__ == "__main__":
    unittest.main()
