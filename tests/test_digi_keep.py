"""Decoder map: how long heard stations stay (cfg.digi_map_keep_min, 0 = for good) and the steps on the way out."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from modules.digi import map_layer as ML


class KeepTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        ML.set_keep_minutes(15, rebase=False)
        ML._keep["since"] = 0.0

    def _layer(self, ages_s, now):
        lay = ML.DigiStationsLayer()
        for i, a in enumerate(ages_s):
            lay.add(f"PA{i}AA", 52.0, 5.0 + i, "", when=now - a)
        return lay

    def test_steps(self):
        ML.set_keep_minutes(10, rebase=False)
        now = 1_000_000.0
        self.assertEqual(ML.fade(ML.age_frac(now - 0.79 * 600, now)), 0.0)          # full until 80 %
        self.assertGreater(ML.fade(ML.age_frac(now - 0.85 * 600, now)), 0.0)        # then fading
        self.assertLess(ML.age_frac(now - 0.89 * 600, now), ML.LABEL_OFF_AT)
        self.assertGreaterEqual(ML.age_frac(now - 0.91 * 600, now), ML.LABEL_OFF_AT)  # callsign gone
        self.assertGreaterEqual(ML.age_frac(now - 0.96 * 600, now), ML.PATH_OFF_AT)   # path gone
        lay = self._layer([60, 0.96 * 600, 1.01 * 600], now)
        lay.prune(now)
        self.assertEqual(sorted(lay.stations()), ["PA0AA", "PA1AA"])                 # at 100 % the station goes

    def test_zero_is_for_good(self):
        ML.set_keep_minutes(0, rebase=False)
        now = 1_000_000.0
        lay = self._layer([60, 3600, 86400 * 3], now)
        lay.prune(now)
        self.assertEqual(len(lay.stations()), 3)
        self.assertEqual(ML.age_frac(now - 86400 * 3, now), 0.0)

    def test_change_counts_from_now(self):
        """Shorter keep time: nothing goes because of the change; it all stays until the new time has run."""
        now = 1_000_000.0
        ML.set_keep_minutes(60, rebase=False)
        lay = self._layer([20 * 60, 50 * 60], now)
        ML.set_keep_minutes(10, rebase=True, now=now)
        lay.prune(now + 60)
        self.assertEqual(len(lay.stations()), 2)
        self.assertEqual(ML.fade(ML.age_frac(now - 50 * 60, now + 60)), 0.0)
        lay.prune(now + 10 * 60 + 1)
        self.assertEqual(len(lay.stations()), 0)
        lay = self._layer([0], now + 20 * 60)                                       # heard after the change: its own time
        self.assertEqual(ML.age_frac(now + 20 * 60, now + 25 * 60), 0.5)

    def test_one_station_per_call(self):
        """PA0ABC, PA0ABC/P and EA8/PA0ABC are one station on the map, shown as last heard."""
        lay = ML.DigiStationsLayer()
        lay.add("PA0ABC", 52.0, 5.0, "", when=100.0)
        lay.add("PA0ABC/P", 52.1, 5.1, "", when=200.0)
        lay.add("EA8/PA0ABC", 28.0, -15.0, "cq", when=300.0)
        lay.add("PA0ABD", 52.0, 5.0, "", when=300.0)
        st = lay.stations()
        self.assertEqual(sorted(st), ["PA0ABC", "PA0ABD"])
        self.assertEqual(st["PA0ABC"]["call"], "EA8/PA0ABC")
        self.assertEqual(st["PA0ABC"]["n"], 3)
        from modules.digi.map_layer import _xy
        q = _xy(28.0, -15.0)
        self.assertEqual(lay.station_at(q.x(), q.y(), 5), "EA8/PA0ABC")
        lay.set_selected("PA0ABC/P")
        self.assertEqual(lay._selected, "PA0ABC")

    def test_same_point_labels_stack(self):
        """Two stations on the same point: the callsigns go below each other, not on top of each other."""
        from PySide6.QtGui import QImage, QPainter
        from unittest import mock
        import time
        lay = ML.DigiStationsLayer()
        now = time.time()
        lay.add("DM7OPW", 51.5, 12.0, "", when=now)
        lay.add("DK7OPW", 51.5, 12.0, "", when=now - 5)
        img = QImage(400, 200, QImage.Format.Format_ARGB32)
        p = QPainter(img)
        drawn = []
        real = QPainter.drawText
        with mock.patch.object(QPainter, "drawText", lambda self, pt, txt: (drawn.append((txt, pt.y())), real(self, pt, txt))):
            lay.paint(p, None)
        p.end()
        ys = {t: y for t, y in drawn}                   # last draw = the coloured text (after its shadow)
        self.assertIn("DM7OPW", ys)
        self.assertIn("DK7OPW", ys)
        self.assertGreater(abs(ys["DM7OPW"] - ys["DK7OPW"]), 5)
        self.assertLess(ys["DM7OPW"], ys["DK7OPW"])     # newest on top

    def test_paints_at_every_step(self):
        from PySide6.QtGui import QImage, QPainter
        ML.set_keep_minutes(10, rebase=False)
        import time
        now = time.time()
        lay = self._layer([0, 0.85 * 600, 0.92 * 600, 0.97 * 600], now)
        img = QImage(400, 200, QImage.Format.Format_ARGB32)
        p = QPainter(img)
        lay.paint(p, None)
        p.end()


if __name__ == "__main__":
    unittest.main()
