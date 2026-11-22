"""Tests voor hud/bands_model.py (band radar, activiteit, richting, frequentie)."""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.propagation import PropagationEngine
from hud import bands_model as BM

NOW = dt.datetime(2026, 11, 22, 13, 36, tzinfo=dt.timezone.utc)


class BandsModelTests(unittest.TestCase):

    def test_level_for(self):
        self.assertEqual([BM.level_for(p) for p in (0, 19, 20, 49, 50, 79, 80, 100)],
                         [0, 0, 1, 1, 2, 2, 3, 3])

    def test_radar_grid_shape_and_day_night(self):
        g = BM.radar_grid(PropagationEngine(), 52.0, 5.0, now=NOW)
        self.assertEqual(list(g), BM.RADAR_BANDS)
        self.assertTrue(all(len(v) == 24 for v in g.values()))
        # 160 m: 's nachts beter dan midden op de dag; 10 m andersom
        self.assertGreaterEqual(g["160m"][2], g["160m"][12])
        self.assertGreaterEqual(g["10m"][12], g["10m"][2])

    def test_next_change(self):
        grid = {b: [0] * 24 for b in BM.RADAR_BANDS}
        grid["10m"] = [80] * 15 + [0] * 9            # 10 m sluit om 15:00
        self.assertEqual(BM.next_change(grid, NOW), (15, "10m", "closes"))
        flat = {b: [0] * 24 for b in BM.RADAR_BANDS}
        self.assertIsNone(BM.next_change(flat, NOW))

    def test_spot_history_buckets_and_dedup(self):
        h = BM.SpotHistory()
        spots = [{"time": "13:35", "dx": "N0YO", "freq_khz": 24916.0, "band": "12m"},
                 {"time": "13:35", "dx": "N0YO", "freq_khz": 24916.0, "band": "12m"},  # dubbel
                 {"time": "13:02", "dx": "K3IE", "freq_khz": 21045.0, "band": "15m"},
                 {"time": "11:00", "dx": "OLD", "freq_khz": 7010.0, "band": "40m"}]    # > 1 uur
        h.add(spots, NOW)
        act = h.activity(NOW)
        self.assertEqual(act["12m"][11], 1)
        self.assertEqual(sum(act["15m"]), 1)
        self.assertNotIn("40m", act)
        self.assertEqual(h.counts(NOW), {"12m": 1, "15m": 1})

    def test_spot_time_across_midnight(self):
        late = dt.datetime(2026, 11, 22, 0, 10, tzinfo=dt.timezone.utc)
        self.assertEqual(BM._spot_time("23:55", late).day, 21)

    def test_best_directions_skips_own_region(self):
        best = BM.best_directions(PropagationEngine(), 52.0, 5.0, now=NOW)
        self.assertEqual(set(best), set(BM.RADAR_BANDS))
        self.assertTrue(all(r != "EU" for r, _ in best.values()))

    def test_try_freq(self):
        self.assertEqual(BM.try_freq("20m", "FT8")[0], "FT8")
        self.assertEqual(BM.try_freq("20m", "FT8")[1], 14074.0)
        self.assertEqual(BM.try_freq("30m", "All", "SSB")[0], "FT8")   # geen SSB op 30 m


if __name__ == "__main__":
    unittest.main()
