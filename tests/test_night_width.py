"""Dag/nacht-overgang (6.0.16): diepe nacht vanaf zon −12°, grijze lijn ±6° rond de horizon."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])


def _alpha_at(img, lon: float, lat: float = 0.0) -> int:
    x = int((lon + 180) / 360 * img.width())
    y = int((90 - lat) / 180 * img.height())
    return img.pixelColor(min(x, img.width() - 1), min(y, img.height() - 1)).alpha()


class NightWidthTests(unittest.TestCase):
    # Zon boven (0°, 0°): op de evenaar is de zonnehoogte 90° − |lengte|

    @classmethod
    def setUpClass(cls):
        from modules import mapview as MV
        cls.MV = MV
        cls.night, cls.gray = MV.render_night_gray(0.0, 0.0)

    def test_full_night_from_minus_12(self):
        self.assertEqual(_alpha_at(self.night, 106), self.MV.NIGHT_ALPHA)   # zon −16°
        self.assertEqual(_alpha_at(self.night, 150), self.MV.NIGHT_ALPHA)   # diepe nacht

    def test_twilight_is_partly_dark(self):
        a = _alpha_at(self.night, 94)                                        # zon −4°
        self.assertGreater(a, 0)
        self.assertLess(a, self.MV.NIGHT_ALPHA)

    def test_day_side_not_dark(self):
        self.assertEqual(_alpha_at(self.night, 60), 0)                        # zon +30°

    def test_grayline_within_six_degrees(self):
        self.assertGreater(_alpha_at(self.gray, 90), 0)                       # op de horizon
        self.assertEqual(_alpha_at(self.gray, 100), 0)                        # zon −10°: buiten de band
        self.assertEqual(_alpha_at(self.gray, 80), 0)                         # zon +10°: buiten de band


if __name__ == "__main__":
    unittest.main()
