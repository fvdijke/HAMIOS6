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

    def _resize(self, panel, at, dx: int, dy: int):
        """Rand of hoek op plek 'at' (in het paneel) verslepen."""
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        ref = panel.parentWidget()
        p0 = panel.mapTo(ref, at)
        QTest.mousePress(panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        for i in range(1, 6):
            QTest.mouseMove(panel, panel.mapFrom(ref, p0 + QPoint(dx * i // 5, dy * i // 5)))
        QTest.mouseRelease(panel, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           panel.mapFrom(ref, p0 + QPoint(dx, dy)))
        self.app.processEvents()

    def test_overview_resize_does_not_loop(self):
        """6.1.2: rand van Overzicht slepen liet HAMIOS vastlopen (kolommen sprongen heen en weer)."""
        from PySide6.QtCore import QPoint
        win, op = self.win, self.win.overview_popup
        win.dock.overview.setChecked(True)
        self.app.processEvents()
        if not op.tips._cards:
            op.tips._rebuild()
            self.app.processEvents()
        calls = []
        orig = win._layout
        op._mover._relayout = lambda: (calls.append(1), orig())
        try:
            self._resize(op, QPoint(op.width() - 2, op.height() // 2), -650, 0)
            n_drag = len(calls)
            for _ in range(20):
                self.app.processEvents()
            self.assertLess(op.width(), 700)
            self.assertEqual(op.tips._cols, op.tips._cols_for_width())
            self.assertLessEqual(n_drag, 10)
        finally:
            op._mover._relayout = orig
            op._mover.reset()
            win.dock.overview.setChecked(False)
            self.app.processEvents()

    def test_edges_and_corners(self):
        from PySide6.QtCore import QPoint
        m = self.win.views["map"].space._mover
        w, h = m.panel.width(), m.panel.height()
        self.assertEqual(m.edge_at(QPoint(w - 2, h - 2)), "br")
        self.assertEqual(m.edge_at(QPoint(1, h // 2)), "l")
        self.assertEqual(m.edge_at(QPoint(w // 2, h - 2)), "b")
        self.assertEqual(m.edge_at(QPoint(w // 2, h // 2)), "")           # midden: verslepen
        g = m.chrome.geometry().center()
        self.assertEqual(m.edge_at(QPoint(g.x(), 1)), "t")                 # boven de knopjes: rand
        self.assertEqual(m.chrome.y(), 4)
        self.assertEqual(m.edge_at(QPoint(g.x(), 5)), "")                  # op een knopje (in de randzone): niet

    def test_resize_from_corner_persists_and_resets(self):
        from PySide6.QtCore import QPoint
        page = self.win.views["map"]
        card = page.space
        before = card.geometry()
        self._resize(card, QPoint(card.width() - 2, card.height() - 2), 120, 80)
        x, y, w, h = self.cfg.panel_pos["map.space"]
        self.assertEqual((x, y), (before.x(), before.y()))                 # linksboven blijft staan
        self.assertAlmostEqual(w, before.width() + 120, delta=2)
        self.assertAlmostEqual(h, before.height() + 80, delta=2)
        page.update_layout()                                               # nieuwe indeling houdt het formaat
        self.assertEqual(card.geometry().getRect(), (x, y, w, h))
        self.assertTrue(page.mask().contains(QPoint(x + w - 5, y + h - 5)))   # masker volgt
        self._drag(card, 40, 0)                                            # daarna verslepen: formaat blijft
        self.assertEqual(self.cfg.panel_pos["map.space"][2:], [w, h])
        page._reset_positions()
        self.assertEqual(card.geometry(), before)

    def test_resize_left_edge_and_minimum(self):
        from PySide6.QtCore import QPoint
        page = self.win.views["map"]
        card = page.nextpass
        right = card.geometry().right()
        self._resize(card, QPoint(1, card.height() // 2), 3000, 0)           # veel te smal willen
        mw, _mh = card._mover.min_size()
        self.assertEqual(card.width(), mw)                                 # niet kleiner dan de inhoud
        self.assertEqual(card.geometry().right(), right)                   # rechterkant bleef staan
        page._reset_positions()

    def test_sats_launches_panel_resizes(self):
        from PySide6.QtCore import QPoint
        self.win.dock.select("sats")
        self.app.processEvents()
        page = self.win.views["sats"]
        pnl = page.launches
        before = pnl.geometry()
        self._resize(pnl, QPoint(1, 1), -100, -60)                         # linksboven groter
        self.assertGreater(pnl.width(), before.width() + 50)
        self.assertGreater(pnl.height(), before.height() + 30)
        self.assertEqual(len(self.cfg.panel_pos["sats.launches"]), 4)
        page._reset_positions()
        # De standaardhoogte volgt de inhoud (Doppler/Lanceringen laden op de achtergrond),
        # dus alleen de opgeslagen plek, breedte en rechterkant vergelijken.
        self.assertNotIn("sats.launches", self.cfg.panel_pos or {})
        self.assertEqual(pnl.width(), before.width())
        self.assertEqual(pnl.geometry().right(), before.right())
        self.win.dock.select("map")
        self.app.processEvents()

    def test_pass_click_rings_satellite(self):
        from PySide6.QtWidgets import QTableWidgetItem
        self.win.dock.select("sats")
        self.app.processEvents()
        page = self.win.views["sats"]
        tbl = page.row_frame._table
        old = list(getattr(self.cfg, "sat_selected", []) or [])
        self.cfg.sat_selected = ["ISS (ZARYA)", "AO-91"]
        try:
            tbl.blockSignals(True)
            tbl.setRowCount(3)
            for r, n in enumerate(["ISS", "AO-91", "ISS"]):
                tbl.setItem(r, 0, QTableWidgetItem(n))
            tbl.blockSignals(False)
            lay = self.core.map._sat_layer
            page._pass_clicked(2, 1)                                      # pass van de ISS aangeklikt
            self.assertEqual(lay.highlight, "ISS (ZARYA)")                # ring op de kaart
            self.assertEqual(page.row_frame.rows(), [0, 2])               # kader om alle ISS-passen
            page._pass_clicked(1, 0)                                      # andere satelliet
            self.assertEqual(lay.highlight, "AO-91")
            self.assertEqual(page.row_frame.rows(), [1])
            page._pass_clicked(1, 3)                                      # nog eens: uit
            self.assertEqual(lay.highlight, "")
            self.assertEqual(page.row_frame.rows(), [])
            dw = page.doppler_w                                           # Doppler volgt de keuze
            l1 = "1 25544U 98067A   26326.17166235  .00010101  00000-0  18757-3 0  9994"
            l2 = "2 25544  51.6321 238.2738 0007393  52.3454 307.8204 15.49546258596247"
            names = ("AO-91", "ISS (ZARYA)", "SO-50")
            old_src = dw._source
            dw._source = lambda: ({n: (l1, l2) for n in names}, 52.0, 5.0)
            dw._tx[25544] = []                                            # zenders 'bekend': geen download
            dw._sats_sig = tuple(sorted(names))
            combo = dw._sat
            combo.blockSignals(True)
            combo.clear()
            for n in ("AO-91", "ISS (ZARYA)", "SO-50"):
                combo.addItem(n.split("(")[0].strip(), n)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
            page._pass_clicked(0, 0)                                      # ISS in Passes
            self.assertEqual(combo.currentData(), "ISS (ZARYA)")
            self.core.map.sat_clicked.emit("SO-50")                       # op de kaart
            self.assertEqual(combo.currentData(), "SO-50")
            page.doppler_w._follow.setChecked(True)                       # Follow aan: niet wisselen
            try:
                self.assertFalse(page.select_doppler("AO-91"))
                self.assertEqual(combo.currentData(), "SO-50")
            finally:
                page.doppler_w._follow.setChecked(False)
                dw._source = old_src
        finally:
            self.cfg.sat_selected = old
            self.win.dock.select("map")
            self.app.processEvents()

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
        self.assertIsNotNone(op._mover.chrome.close_btn)     # greep + kruisje zoals de andere panelen
        # Zo hoog als de kaartjes, maar nooit hoger dan de ruimte tussen bovenbalk en dock
        # (zelfde regel als HudWindow._layout). Op een trage runner komen de kaartjes pas na de
        # eerste indeling; de nieuwe hoogte volgt dan na een paar rondes van de event-loop.
        from PySide6.QtTest import QTest
        from hud import style as S
        def expected():
            r = win._root.rect()
            room = (r.height() - 2 * S.MARGIN - S.DOCK_H) - (2 * S.MARGIN + S.TOPBAR_H)
            return max(140, min(op.preferred_height(op.width()), room))
        for _ in range(40):                                   # hooguit ~2 s
            if op.height() >= expected() - 1:
                break
            QTest.qWait(50)
        self.assertGreaterEqual(
            op.height(), expected() - 1,
            f"venster {win._root.size().toTuple()}, nodig {op.preferred_height(op.width())}, "
            f"breedte {op.width()}, kaartjes {len(op.tips._cards)}")
        before = op.pos()
        self._drag(op, -80, -120)
        self.assertIn("win.overview", self.cfg.panel_pos)
        win._layout()                                         # nieuwe indeling houdt de plek
        self.assertEqual(op.pos(), before + __import__("PySide6.QtCore", fromlist=["QPoint"]).QPoint(-80, -120))
        op._mover.reset()                                      # dubbelklik op de greep
        self.assertNotIn("win.overview", self.cfg.panel_pos)
        self.assertEqual(op.pos(), before)
        op._mover.chrome.close_btn.clicked.emit()             # het kruisje sluit hem, dock volgt
        self.assertTrue(op.isHidden())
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
