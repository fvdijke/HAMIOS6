"""One band palette for the whole app (modules/band_colors.py)."""

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])

from modules import band_colors as BC


class BandColorTests(unittest.TestCase):

    def test_every_band_its_own_colour(self):
        cols = [BC.band_color(n) for n, _a, _b in BC.BAND_RANGES]
        self.assertEqual(len(set(cols)), len(cols))
        self.assertEqual(BC.band_color("60m") != BC.band_color("40m"), True)
        self.assertEqual(BC.band_color(""), BC.NO_BAND)

    def test_frequency_to_colour(self):
        self.assertEqual(BC.band_color_khz(14074), BC.band_color("20m"))
        self.assertEqual(BC.band_color_khz(5357), BC.band_color("60m"))
        self.assertEqual(BC.band_color_khz(144174), BC.band_color("2m"))
        self.assertEqual(BC.band_color_khz(7305), BC.band_color("40m"))      # a spot just off the band
        self.assertEqual(BC.band_color_khz(0), BC.NO_BAND)

    def test_all_parts_use_the_same_palette(self):
        from modules.layers import _band_color
        from modules.panels5 import _BAND_COLORS_HF, BandHistChart, _band_color_name
        from modules.advice_panel import _BAND_CLR
        from modules.digi.map_layer import band_color as digi_color
        from hud.meteor_layers import BAND_COLORS as METEOR
        for band, lo, hi in BC.BAND_RANGES:
            want = BC.band_color(band)
            mid = (lo + hi) / 2
            self.assertEqual(_band_color(mid).name(), want, band)             # DX spots / PSK reports on the map
            self.assertEqual(_band_color_name(mid), want, band)
            self.assertEqual(digi_color(band), want, band)                    # decoder
            self.assertEqual(METEOR[band].name(), want, band)                 # meteor scatter
        for d in (_BAND_COLORS_HF, BandHistChart.COLORS, _BAND_CLR):          # band charts, history, advice
            for band, c in d.items():
                self.assertEqual(c, BC.band_color(band), band)


if __name__ == "__main__":
    unittest.main()
