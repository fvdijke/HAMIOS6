"""Weerlagen: Mercator-omrekening, wolkenlaag, aan/uit via de Lagen en eigen laag per scherm."""

import os
import sys
import unittest

_KEEP: list = []          # Cores leven door tot het einde (zoals in het programma)
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class WeatherMathTests(unittest.TestCase):

    def test_mercator_rows(self):
        from hud.weather import mercator_rows
        rows, ok = mercator_rows(1024, 2048)
        self.assertEqual(rows[512], 1024)                 # evenaar = midden van het Mercator-beeld
        self.assertFalse(ok[0])                           # 89,9°: buiten Mercator
        self.assertTrue(ok[512])
        lat60 = int((90 - 60) / 180 * 1024)               # Mercator rekt hoge breedtes op:
        self.assertAlmostEqual(int(rows[lat60]), 595, delta=3)   # 60° N op 29 % i.p.v. 17 % van de hoogte

    def test_equirect_keeps_shape_and_blanks_poles(self):
        from hud.weather import mercator_to_equirect
        merc = np.full((512, 512, 4), 200, dtype=np.uint8)
        out = mercator_to_equirect(merc, 400, 200)
        self.assertEqual(out.shape, (200, 400, 4))
        self.assertEqual(out[0, 0, 3], 0)                 # pool: leeg
        self.assertEqual(out[100, 200, 3], 200)

    def test_clouds_transparent_where_clear_or_no_data(self):
        from hud.weather import clouds_overlay
        g = np.array([[40, 120, 240, 240]], dtype=np.float32)
        valid = np.array([[True, True, True, False]])
        a = clouds_overlay(np.repeat(g, 5, axis=0), np.repeat(valid, 5, axis=0))[2, :, 3]
        self.assertEqual(a[0], 0)                         # warm/helder: weg
        self.assertGreater(a[2], a[1])                    # koude hoge wolk sterker dan lage
        self.assertEqual(a[3], 0)                         # geen gegevens: weg


class WeatherLayerTests(unittest.TestCase):

    def test_toggle_fetches_once_and_shows(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        with mock.patch("hud.core.NoaaDataManager.refresh"), mock.patch("hud.core.save_config"):
            from modules.config import AppConfig
            from hud.cat_controller import CatController
            from hud.core import Core
            cfg = AppConfig()
            core = Core(cfg, CatController(cfg))
            _KEEP.append(core)         # niet opruimen tijdens de testrun (threads/timers)
            started = []
            with mock.patch("hud.weather.WeatherFetch.start", lambda self: started.append(list(self.kinds))):
                core.set_layer("show_clouds", True)
                self.assertEqual(started, [["clouds"]])
                self.assertTrue(core.weather_items["clouds"].isVisible())
                img = QImage(2048, 1024, QImage.Format.Format_RGBA8888)
                core._on_weather("clouds", img, 123)
                core._wx_thread = None
                core.set_layer("show_clouds", False)
                core.set_layer("show_clouds", True)       # al een beeld: niet opnieuw ophalen
                self.assertEqual(started, [["clouds"]])
                self.assertAlmostEqual(core.weather_items["clouds"].scale(), 2.0)   # 2048 → 4096 kaart
                self.assertIn("show_precip", core.LAYER_ATTRS)                       # eigen keuze per scherm

    def test_weather_baked_under_night_and_grayline(self):
        """Wolken liggen ónder nacht en grijze lijn: die vallen er overheen."""
        from PySide6.QtGui import QImage, QColor
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules import mapview as MV
        from hud.weather import WeatherItem
        m = MV.MapView()
        _KEEP.append(m)
        it = WeatherItem(0.8)
        m.scene().addItem(it)
        m.add_under_overlay(it)
        white = QImage(64, 32, QImage.Format.Format_ARGB32)
        white.fill(QColor(255, 255, 255, 255))                   # volledig dichte 'wolk'
        it.set_image(white)
        it.setVisible(True)
        night = QImage(64, 32, QImage.Format.Format_ARGB32)
        night.fill(QColor(0, 0, 0, 200))
        m._night._image = night
        m._night.setVisible(True)
        m._compose_base()
        self.assertGreater(m._baked.zValue(), 0.7)               # boven kaart, tegels en kustlijnen
        px = m._baked.pixmap().toImage().pixelColor(10, 10)
        self.assertLess(px.red(), 120)                           # nacht over de wolk: donker


if __name__ == "__main__":
    unittest.main()
