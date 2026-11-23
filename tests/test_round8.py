"""Ronde 8: eigen lagen per scherm, panelen aan/uit, vensterknoppen, afsluiten,
vullende kaart, Console-lagen en één opstartscherm."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class WindowTests(unittest.TestCase):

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

    @classmethod
    def tearDownClass(cls):
        from PySide6.QtCore import QEvent
        cls.win.close()
        cls.win.deleteLater()
        cls.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        for p in cls._patches:
            p.stop()

    def test_layers_are_separate_per_view(self):
        w, c = self.win, self.cfg
        w.dock.select("map")
        self.app.processEvents()
        self.core.set_layer("show_grayline", True)
        self.core.set_layer("sat_visible", False)
        w.dock.select("sats")
        self.app.processEvents()
        self.assertTrue(c.sat_visible)                       # Sats: standaard satellieten aan
        self.core.set_layer("show_grayline", False)           # alleen voor Sats
        w.dock.select("map")
        self.app.processEvents()
        self.assertTrue(c.show_grayline)                      # Kaart houdt zijn eigen lagen
        self.assertFalse(c.sat_visible)
        w.dock.select("sats")
        self.app.processEvents()
        self.assertFalse(c.show_grayline)
        w.dock.select("map")

    def test_map_panels_switch_and_persist(self):
        page = self.win.views["map"]
        self.win.dock.select("map")
        page._show_card("lightning", False)
        self.assertTrue(page.lightning.isHidden())
        self.assertFalse(self.cfg.map_panels["lightning"])
        self.assertFalse(page.layers.panel_checks["lightning"].isChecked())
        page.layers.panel_checks["brief"].setChecked(False)  # ook via het Lagen-paneel
        self.assertFalse(page.btn_brief.isChecked())
        page._show_card("lightning", True)
        page.layers.panel_checks["brief"].setChecked(True)

    def test_sats_panels_in_own_layers(self):
        self.win.dock.select("sats")
        self.app.processEvents()
        page = self.win.views["sats"]
        self.assertIn("passes", page.layers.panel_checks)
        page._show_panel("doppler", False)
        self.assertTrue(page.doppler.isHidden())
        page._show_panel("doppler", True)
        self.win.dock.select("map")

    def test_window_controls_order_and_exit_question(self):
        wc = self.win.winctl
        lay = wc.layout()
        order = [lay.itemAt(i).widget() for i in range(lay.count())]
        self.assertEqual(order, [wc.help_btn, wc.gear, wc.full, wc.exit_btn])  # help, instellingen, vol scherm, afsluiten
        self.assertGreater(wc.x(), self.win.catbar.x())           # helemaal rechts
        from hud.sheet import HudSheet
        self.win.confirm_exit()
        sheets = self.win.centralWidget().findChildren(HudSheet)
        self.assertEqual(len(sheets), 1)                          # eerst vragen
        self.assertTrue(self.win.isVisible())
        sheets[0].cancel()

    def test_map_fills_window(self):
        m = self.core.map
        vw, vh = m.viewport().width(), m.viewport().height()
        from modules import mapview as mv
        self.assertAlmostEqual(m._fit_scale(), max(vw / mv.MAP_W, vh / mv.MAP_H))

    def test_console_layers_and_propmap_need(self):
        self.win.dock.select("console")
        page = self.win.views["console"]
        self.assertIn(page.btn_layers, page.dock_buttons())
        page.layers_popup._set("console_drap", True)
        self.assertTrue(self.cfg.console_drap)
        page.layers_popup._set("console_drap", False)
        self.win.dock.select("map")


class SplashTests(unittest.TestCase):

    def test_scaled_host_matches_boot_image(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py")
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules.config import AppConfig
        from hud.splash import ScaledSplashHost, SplashScreen
        s = SplashScreen(AppConfig())
        h = ScaledSplashHost(s, 0.8)
        self.assertEqual((h.width(), h.height()), (720, 448))     # 900×560 × 0,8
        s.finish()
        self.assertFalse(h.isVisible())
        h.deleteLater()


if __name__ == "__main__":
    unittest.main()
