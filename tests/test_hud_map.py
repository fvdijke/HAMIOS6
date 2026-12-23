"""Rooktest van de Map view met de echte kern (offscreen, zonder start(): geen netwerk)."""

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

import hud.core
import hud.map_page
import hud.window
from modules.config import AppConfig
from hud.cat_controller import CatController
from hud.core import Core
from hud.window import HudWindow

_app = QApplication.instance() or QApplication([])


class HudMapTests(unittest.TestCase):

    def setUp(self):
        for mod in (hud.core, hud.window, hud.map_page):     # nooit de echte config schrijven
            p = mock.patch.object(mod, "save_config", lambda *a, **k: None)
            p.start()
            self.addCleanup(p.stop)
        # geen netwerk in tests: NOAA-ophaalronde uitzetten
        p = mock.patch("modules.charts.NoaaDataManager.refresh", lambda self: None)
        p.start()
        self.addCleanup(p.stop)
        self.cfg = AppConfig()
        self.cat = CatController(self.cfg)
        self.core = Core(self.cfg, self.cat)
        self.win = HudWindow(self.cfg, cat=self.cat, core=self.core)
        self.win.resize(1600, 1000)
        self.win.show()
        _app.processEvents()
        self.page = self.win.views["map"]

    def tearDown(self):
        self.win.close()
        # kern en venster echt opruimen: anders leven timers en signalen door
        # in volgende tests (netwerk, verwijderde schermen)
        self.core.data_mgr.stop()
        for obj in (self.win, self.core, self.cat):
            obj.deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        _app.processEvents()
        import gc
        gc.collect()

    def test_map_view_uses_real_map(self):
        self.assertEqual(self.win.current, "map")
        self.assertTrue(self.win.map.isVisible())
        self.assertTrue(self.win.backdrop.isHidden())
        self.win.dock.select("bands")
        self.assertTrue(self.win.map.isHidden())
        self.assertEqual(self.win.backdrop.mode, "blur")
        self.win.dock.select("sats")                      # Sats toont ook de echte kaart
        self.assertTrue(self.win.map.isVisible())

    def test_dock_same_buttons_everywhere_others_grey(self):
        from hud.dock import PANEL_SLOTS
        lay = self.win.dock._panel_lay

        def shown():
            return [lay.itemAt(i).widget() for i in range(lay.count())]
        self.win.dock.select("map")
        on_map = shown()
        self.assertEqual(len(on_map), len(PANEL_SLOTS))                   # vaste volgorde, alle vakken
        page = self.win.views["map"]
        self.assertIs(on_map[0], page.btn_layers)
        self.assertTrue(page.btn_layers.isEnabled())
        self.win.dock.select("listen")
        on_listen = shown()
        self.assertEqual(len(on_listen), len(PANEL_SLOTS))
        self.assertTrue(self.win.dock.panel_area.isVisibleTo(self.win.dock))
        self.assertFalse(any(w.isEnabled() for w in on_listen))           # niets van Luisteren: alles grijs
        self.win.dock.select("bands")
        texts = [w.text() for w in shown()]
        self.win.dock.select("console")
        self.assertEqual(texts, [w.text() for w in shown()])              # zelfde knoppen, zelfde plek

    def test_coastlines_only_style_greys_coast_layer(self):
        lay = self.page.layers
        self.cfg.show_coast = True
        self.core.set_map_style("vector")
        lay.sync()
        cb = lay.checks["show_coast"]
        self.assertFalse(cb.isEnabled())
        self.assertFalse(cb.isChecked())
        self.assertTrue(self.cfg.show_coast)                    # eigen keuze blijft bewaard
        self.core.set_map_style("classic")
        lay.sync()
        self.assertTrue(cb.isEnabled())
        self.assertTrue(cb.isChecked())

    def test_path_layer_hides_and_shows_the_path(self):
        m = self.core.map
        m.show_path(40.0, -74.0)
        self.assertTrue(m._gc_line.isVisible())
        cb = self.page.layers.checks["show_path"]
        cb.setChecked(False)                                     # Lagen-menu: Pad uit
        self.assertFalse(self.cfg.show_path)
        self.assertFalse(m._gc_line.isVisible())
        m.show_path(35.0, 139.0)                                 # nieuw pad blijft verborgen
        self.assertFalse(m._gc_line.isVisible())
        cb.setChecked(True)
        self.assertTrue(m._gc_line.isVisible())

    def test_coastlines_only_has_no_fill(self):
        from hud.coast import CoastLayer
        c = CoastLayer()
        c.set_style("vector")
        self.assertIsNone(c._brush)                             # alleen de lijn, geen landvulling
        c.set_style("classic")
        self.assertIsNotNone(c._brush)                          # vlakke stijl: wel gevuld

    def test_layer_toggle_updates_cfg_and_map(self):
        self.page.btn_layers.setChecked(True)
        self.assertFalse(self.page.layers.isHidden())
        cb = self.page.layers.checks["show_aurora"]
        cb.setChecked(True)
        self.assertTrue(self.cfg.show_aurora)
        self.assertTrue(self.core.map._aurora.isVisible())
        cb.setChecked(False)
        self.assertFalse(self.cfg.show_aurora)

    def test_map_style_switch(self):
        self.core.set_map_style("dark")
        self.assertEqual(self.cfg.map_style, "dark")
        self.assertEqual(self.core.map.style, "dark")
        self.core.set_map_style("light")                     # removed style (older config): classic
        self.assertEqual(self.core.map.style, "classic")

    def test_layers_panel_moves_and_closes_like_the_others(self):
        from PySide6.QtCore import QPoint
        p = self.page
        p.btn_layers.setChecked(True)
        m = p.layers._mover
        m._store(QPoint(30, 40))
        p.update_layout()
        self.assertEqual(p.layers.pos(), QPoint(30, 40))
        p._reset_positions()
        self.assertNotEqual(p.layers.pos(), QPoint(30, 40))
        m.chrome.close_btn.clicked.emit()
        self.assertFalse(p.btn_layers.isChecked())
        self.assertTrue(p.layers.isHidden())

    def test_mask_lets_clicks_through_to_map(self):
        self.page.update_layout()
        mask = self.page.mask()
        self.assertTrue(mask.contains(self.page.brief.geometry().center()))
        empty = self.page.rect().center()
        empty.setY(self.page.height() - 40)                 # kaartgebied onder de briefing
        self.assertFalse(mask.contains(empty))

    def test_alerts_count_on_bell(self):
        self.core.alerts.add("⚡", "test", "#fff", "src")
        self.assertEqual(self.core.alerts.unread, 1)
        self.assertEqual(self.win.topbar.badge.text(), "1")
        self.assertFalse(self.win.topbar.badge.isHidden())
        self.win.topbar.bell.click()
        self.assertEqual(self.core.alerts.unread, 0)


if __name__ == "__main__":
    unittest.main()
