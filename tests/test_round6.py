"""Ronde 6: eigen nummerstations, openingen vandaag, opstartscherm, muis-over, paneelhoogtes."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class LogicTests(unittest.TestCase):

    def test_parse_freqs(self):
        from hud.spy_editor import parse_freqs
        self.assertEqual(parse_freqs("4625, 5448.5 6998kHz; x"), ["4625 kHz", "5448.5 kHz", "6998 kHz"])
        self.assertEqual(parse_freqs(""), [])

    def test_openings_today(self):
        from hud.bands_page import openings_today
        grid = {"20m": [0] * 7 + [80] * 10 + [0] * 7, "10m": [0] * 24, "40m": [60] * 3 + [0] * 18 + [70] * 3}
        w = openings_today(grid, ["20m", "10m", "40m"])
        self.assertEqual(w["20m"], [(7, 17)])
        self.assertEqual(w["10m"], [])
        self.assertEqual(w["40m"], [(0, 3), (21, 24)])

    def test_openings_in_qth_time(self):
        from hud.bands_page import openings_today, shift_grid
        grid = {"20m": [0] * 7 + [80] * 10 + [0] * 7, "40m": [60] * 3 + [0] * 18 + [70] * 3}
        w = openings_today(shift_grid(grid, 1), ["20m", "40m"])      # UTC+1
        self.assertEqual(w["20m"], [(8, 18)])
        self.assertEqual(w["40m"], [(0, 4), (22, 24)])
        self.assertEqual(shift_grid(grid, 0), grid)

    def test_start_view_default_is_map(self):
        from modules.config import AppConfig
        c = AppConfig()
        self.assertEqual(c.start_view, "map")
        self.assertTrue(c.map_hover_info)


class StationFileTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")

    def test_add_and_remove_own_station(self):
        from hud import spy_editor as E
        before = len(E.load_raw())
        E.add_station({"name": "TEST-X1", "country": "Testland", "frequencies": ["5000 kHz"],
                       "mode": "USB", "active": True, "schedule": "", "info": ""})
        raw = E.load_raw()
        self.assertEqual(len(raw), before + 1)
        self.assertTrue(raw[-1]["custom"])
        self.assertFalse(E.remove_station("UVB-76 (The Buzzer)"))     # ingebouwd: niet verwijderbaar
        self.assertTrue(E.remove_station("TEST-X1"))
        self.assertEqual(len(E.load_raw()), before)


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
                        mock.patch("hud.core.save_config")]
        for p in cls._patches:
            p.start()
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        from hud.core import Core
        from hud.window import HudWindow
        cls.cfg = AppConfig()
        cls.cfg.hud_view = "space"                       # laatst gebruikt …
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

    def test_starts_on_map(self):
        self.assertEqual(self.win.current, "map")         # … maar opstarten op de Kaart

    def test_hover_info_toggle(self):
        m = self.core.map
        m.set_hover_info(False)
        self.assertFalse(m._hover_info)
        m.set_hover_info(True)
        self.assertTrue(m._hover_info)

    def test_alert_badge_before_bell(self):
        tb = self.win.topbar
        lay = tb.layout()
        self.assertLess(lay.indexOf(tb.badge), lay.indexOf(tb.bell))
        tb.set_alert_count(3)
        self.assertEqual(tb.badge.text(), "3")
        tb.set_alert_count(0)
        self.assertTrue(tb.badge.isHidden())

    def test_sats_panels_not_taller_than_page(self):
        self.win.dock.select("sats")
        self.app.processEvents()
        page = self.win.views["sats"]
        page._fit()
        self.assertLessEqual(page.passes.height(), page.height())
        self.assertLessEqual(page.doppler.height(), page.height())
        self.win.dock.select("map")


if __name__ == "__main__":
    unittest.main()
