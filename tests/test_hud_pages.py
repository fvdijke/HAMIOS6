"""Rooktests van de Bands- en Console-schermen met de echte kern (offscreen, geen netwerk)."""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

if not os.environ.get("HAMIOS6_HOME"):
    # Deze test maakt vensters en de kern aan; zonder omleiding kan er naar de
    # echte config geschreven worden. Draai de tests via run_tests.py.
    raise unittest.SkipTest("run via run_tests.py (sets HAMIOS6_HOME)")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

import hud.console_page
import hud.core
import hud.map_page
import hud.window
from modules.config import AppConfig
from hud.bands_model import RADAR_BANDS
from hud.cat_controller import CatController
from hud.console_model import Workable
from hud.core import Core
from hud.window import HudWindow

_app = QApplication.instance() or QApplication([])


class HudPagesTests(unittest.TestCase):

    def setUp(self):
        for mod in (hud.core, hud.window, hud.map_page, hud.console_page):
            p = mock.patch.object(mod, "save_config", lambda *a, **k: None)
            p.start()
            self.addCleanup(p.stop)
        self.cfg = AppConfig()
        self.cat = CatController(self.cfg)
        self.core = Core(self.cfg, self.cat)
        self.win = HudWindow(self.cfg, cat=self.cat, core=self.core)
        self.win.resize(1600, 1000)
        self.win.show()
        _app.processEvents()

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        _app.processEvents()

    def test_bands_page_fills_radar_and_rows(self):
        self.win.dock.select("bands")
        page = self.win.views["bands"]
        page.recalc()
        self.assertEqual(list(page.radar.grid), RADAR_BANDS)
        self.assertEqual(set(page.rows), set(RADAR_BANDS))
        self.assertTrue(page.rows["20m"].pct.text().endswith("%"))
        self.assertTrue(page.rows["20m"].try_btn.text())

    def test_bands_tune_without_cat_says_so(self):
        page = self.win.views["bands"]
        page._tune("FT8", 14074.0)
        self.assertIn("CAT", page.toast.text())

    def test_console_rig_follows_cat(self):
        self.win.dock.select("console")
        page = self.win.views["console"]
        self.assertFalse(page.rig.band_btns["20m"].isEnabled())     # CAT uit
        self.cat._from_thread.emit(14_074_000)
        _app.processEvents()
        self.assertIn("14.074", page.rig.freq.text())
        self.assertTrue(page.rig.band_btns["20m"].isChecked())
        self.assertTrue(page.rig.band_btns["20m"].isEnabled())

    def test_console_select_station_and_watchlist(self):
        page = self.win.views["console"]
        w = Workable("K3IE", 40.0, -76.0, 21045.0, "15m", 80, 290, 6000, "YO9HP", "United States")
        page._pick(w)
        self.assertEqual(page.station.call.text(), "K3IE")
        self.assertEqual(len(page.station.bars.vals), 12)
        page.station._watch()
        self.assertIn("K3IE", self.cfg.watchlist)
        page.station._tune()                                      # zonder CAT: nette melding
        self.assertTrue(page.station.msg.text())

    def test_dock_shrinks_between_views(self):
        self.win.dock.select("map")
        wide = self.win.dock.width()
        self.win.dock.select("listen")
        self.assertLess(self.win.dock.width(), wide)


if __name__ == "__main__":
    unittest.main()
