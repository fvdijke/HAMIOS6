"""6.0.11: meer contrast dag/nacht, panelen verslepen en verbergen, en in Path een
band aanklikken = die band op de propagatiekaart."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class NightContrastTests(unittest.TestCase):

    def test_deep_night_is_darker(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules import mapview as MV
        night, _gray = MV.render_night_gray(0.0, 0.0)          # zon boven 0°, 0°
        # tegenvoeter (lengte 180°, evenaar): diepe nacht
        c = night.pixelColor(night.width() - 2, night.height() // 2)
        self.assertEqual(c.alpha(), MV.NIGHT_ALPHA)
        self.assertGreater(MV.NIGHT_ALPHA, 200)                 # was 200
        day = night.pixelColor(night.width() // 2, night.height() // 2)
        self.assertEqual(day.alpha(), 0)                        # dag blijft helder


class PanelTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls._patches = [mock.patch("hud.core.NoaaDataManager.refresh"),
                        mock.patch("modules.config.save_config"),
                        mock.patch("hud.core.save_config"),
                        mock.patch("hud.map_page.save_config", create=True)]
        for p in cls._patches:
            p.start()
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        from hud.core import Core
        from hud.window import HudWindow
        cls.cfg = AppConfig()
        cls.cat = CatController(cls.cfg)
        cls.core = Core(cls.cfg, cls.cat)
        cls.win = HudWindow(cls.cfg, cat=cls.cat, core=cls.core)
        cls.win.resize(1600, 1000)
        cls.win.show()
        cls.win.dock.select("map")
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        from PySide6.QtCore import QEvent
        cls.win.close()
        cls.win.deleteLater()
        cls.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        for p in cls._patches:
            p.stop()

    def _drag(self, panel, dx: int, dy: int):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        grip = panel._mover.chrome.grip
        start = QPoint(grip.width() // 2, grip.height() // 2)
        ref = panel.parentWidget()                   # vast punt: het paneel (en de greep) schuift mee
        p0 = grip.mapTo(ref, start)
        QTest.mousePress(grip, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        def at(p):                                   # vast doelpunt → plek t.o.v. de greep nu
            return grip.mapFrom(ref, p)
        for i in range(1, 6):                        # in stapjes: eerst voorbij de drempel
            QTest.mouseMove(grip, at(p0 + QPoint(dx * i // 5, dy * i // 5)))
        QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           at(p0 + QPoint(dx, dy)))
        self.app.processEvents()

    def test_every_panel_has_grip_and_close(self):
        page = self.win.views["map"]
        for p in (page.brief, page.side, page.space, page.lightning, page.nextpass):
            self.assertTrue(hasattr(p, "_mover"), p)
            ch = p._mover.chrome
            self.assertTrue(p.rect().contains(ch.geometry()))   # binnen het paneel
        sats = self.win.views["sats"]
        for p in (sats.passes, sats.doppler):
            self.assertTrue(hasattr(p, "_mover"), p)

    def test_drag_moves_and_persists(self):
        page = self.win.views["map"]
        card = page.space
        before = card.pos()
        self._drag(card, 120, 80)
        self.assertIn("map.space", self.cfg.panel_pos)
        x, y = self.cfg.panel_pos["map.space"]
        self.assertGreater(x, before.x() + 50)
        self.assertGreater(y, before.y() + 30)
        page.update_layout()                          # nieuwe indeling houdt de plek
        self.assertEqual((card.x(), card.y()), (x, y))
        self.assertTrue(page.mask().contains(card.geometry().center()))   # masker volgt
        page._reset_positions()                       # Lagen: terug op hun plek
        self.assertNotIn("map.space", self.cfg.panel_pos)
        self.assertEqual(card.pos(), before)

    def test_drag_stays_inside_page(self):
        page = self.win.views["map"]
        self._drag(page.nextpass, -5000, -5000)
        x, y = self.cfg.panel_pos["map.nextpass"]
        self.assertEqual((x, y), (0, 0))
        page._reset_positions()

    def test_close_hides_and_layers_brings_back(self):
        page = self.win.views["map"]
        btn = page.lightning._mover.chrome.close_btn
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
        self.assertTrue(page.lightning.isHidden())
        self.assertFalse(self.cfg.map_panels["lightning"])
        self.assertFalse(page.layers.panel_checks["lightning"].isChecked())
        page.layers.panel_checks["lightning"].setChecked(True)  # weer aan via Lagen
        self.assertFalse(page.lightning.isHidden())
        # Briefing en zijpaneel lopen via hun dockknop
        QTest.mouseClick(page.side._mover.chrome.close_btn, Qt.MouseButton.LeftButton)
        self.assertFalse(page.btn_side.isChecked())
        self.assertTrue(page.side.isHidden())
        page.layers.panel_checks["side"].setChecked(True)
        self.assertTrue(page.btn_side.isChecked())

    def test_sats_panel_close_and_drag(self):
        self.win.dock.select("sats")
        self.app.processEvents()
        page = self.win.views["sats"]
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.mouseClick(page.doppler._mover.chrome.close_btn, Qt.MouseButton.LeftButton)
        self.assertTrue(page.doppler.isHidden())
        self.assertFalse(self.cfg.sats_panels["doppler"])
        page.layers.panel_checks["doppler"].setChecked(True)
        self.assertFalse(page.doppler.isHidden())
        self._drag(page.passes, 60, 40)
        self.assertIn("sats.passes", self.cfg.panel_pos)
        page._reset_positions()
        self.assertNotIn("sats.passes", self.cfg.panel_pos)
        self.win.dock.select("map")
        self.app.processEvents()

    def test_overview_can_be_moved(self):
        win = self.win
        op = win.overview_popup
        win.dock.overview.setChecked(True)
        self.app.processEvents()
        self.assertTrue(op.isVisible())
        self.assertIsNone(op._mover.chrome.close_btn)        # eigen sluitknop: alleen een greep
        self.assertGreaterEqual(op.height(), op.preferred_height(op.width()) - 1)
        before = op.pos()
        self._drag(op, -80, -120)
        self.assertIn("win.overview", self.cfg.panel_pos)
        win._layout()                                         # nieuwe indeling houdt de plek
        self.assertEqual(op.pos(), before + __import__("PySide6.QtCore", fromlist=["QPoint"]).QPoint(-80, -120))
        op._mover.reset()                                      # dubbelklik op de greep
        self.assertNotIn("win.overview", self.cfg.panel_pos)
        self.assertEqual(op.pos(), before)
        op.hide_popup()
        self.assertFalse(win.dock.overview.isChecked())

    def test_path_band_click_sets_propmap_band(self):
        page = self.win.views["map"]
        page.side.select("path")
        w = page.side._path_w
        w.set_target(40.7, -74.0, "W2")              # New York: raster gevuld
        grid = page.side._path_grid
        grid.resize(400, grid.heightForWidth(400))
        self.app.processEvents()
        from modules import path_forecast as PF
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        self.core.set_propmap_band("20m")
        c = grid._cell(grid.width())
        bi = PF.BANDS.index("40m")
        QTest.mouseClick(grid, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(10, grid.PT + bi * c + c // 2))       # op de bandnaam
        self.assertEqual(self.cfg.propmap_band, "40m")
        self.assertEqual(page.layers.band.currentText(), "40m")      # Lagen volgt
        QTest.mouseClick(grid, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(grid.PL + 5 * c, grid.PT + PF.BANDS.index("15m") * c + c // 2))
        self.assertEqual(self.cfg.propmap_band, "15m")               # ook in de rij zelf
        self.core.set_propmap_band("20m")
        page.side.select("spots")


if __name__ == "__main__":
    unittest.main()
