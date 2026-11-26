"""Gegevensbronnen: instelbare verversingstijden, toepassen op de echte timers, status en paneel."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class SourceValueTests(unittest.TestCase):

    def test_defaults_limits_and_off(self):
        from modules.config import AppConfig
        from hud import sources as SRC
        c = AppConfig()
        self.assertEqual(SRC.value(c, "dx"), 2)
        self.assertEqual(SRC.minutes(c, "tle"), 24 * 60)
        SRC.set_value(c, "dx", 999)
        self.assertEqual(SRC.value(c, "dx"), 30)                 # begrensd
        SRC.set_value(c, "dx", 0)
        self.assertEqual(SRC.value(c, "dx"), 1)                  # dx kan niet uit
        SRC.set_value(c, "eibi", 0)
        self.assertEqual(SRC.minutes(c, "eibi"), 0)              # eibi wel: handmatig
        SRC.set_value(c, "noaa", 12)
        self.assertEqual(c.refresh_interval, 12)                 # NOAA blijft refresh_interval
        SRC.reset(c)
        self.assertEqual((SRC.value(c, "dx"), c.refresh_interval), (2, 5))

    def test_every_timed_source_has_a_description(self):
        from hud import sources as SRC
        from hud.strings import t
        for s in SRC.SOURCES:
            self.assertNotEqual(t("src." + s.key), "src." + s.key, s.key)


class CoreIntervalTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls._p = [mock.patch("hud.core.NoaaDataManager.refresh"), mock.patch("hud.core.save_config")]
        for p in cls._p:
            p.start()
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        from hud.core import Core
        cls.cfg = AppConfig()
        cls.core = Core(cls.cfg, CatController(cls.cfg))

    @classmethod
    def tearDownClass(cls):
        for p in cls._p:
            p.stop()

    def test_intervals_reach_the_real_timers(self):
        from hud import sources as SRC
        c, core = self.cfg, self.core
        SRC.set_value(c, "dx", 4)
        SRC.set_value(c, "psk", 10)
        SRC.set_value(c, "wspr", 7)
        SRC.set_value(c, "iono", 30)
        SRC.set_value(c, "cty", 60)                              # 60 dagen
        SRC.set_value(c, "eibi", 14)
        core.apply_intervals(force=True)
        self.assertEqual(core.map._dx_spots._timer.interval(), 4 * 60_000)
        self.assertEqual(core.map._psk._timer.interval(), 10 * 60_000)
        self.assertEqual(core.wspr._update_interval, 7 * 60)
        self.assertEqual(core.iono.poll_s, 30 * 60)
        from modules import cty
        self.assertEqual(cty.MAX_AGE_S, 60 * 86400)
        self.assertEqual(core._src_timers["eibi"].interval(), 3_600_000)   # lange tijd: elk uur controleren
        SRC.set_value(c, "eibi", 0)
        core.apply_intervals()
        self.assertFalse(core._src_timers["eibi"].isActive())   # uit = handmatig
        SRC.reset(c)
        core.apply_intervals()

    def test_refresh_now_and_status(self):
        core = self.core
        with mock.patch.object(core.map._dx_spots, "_fetch") as fetch:
            core.refresh_source("dx")
            fetch.assert_called_once()
        asked = []
        core.source_refresh_requested.connect(asked.append)
        core.refresh_source("sun")
        self.assertEqual(asked, ["sun"])
        core.mark_source("wspr", False)
        self.assertFalse(core.source_status["wspr"][1])

    def test_panel_changes_cfg_and_shows_status(self):
        from hud.sources_page import SourcesPanel
        p = SourcesPanel(self.core)
        p.spins["weather"].setValue(20)
        self.assertEqual(self.cfg.source_intervals["weather"], 20)
        self.assertEqual(self.core._src_timers["weather"].interval(), 20 * 60_000)
        self.core.mark_source("iono", True)
        self.assertIn("✓", p.status["iono"].text())
        self.assertNotIn("maps", p.spins)                        # eenmalig: geen tijd
        self.assertFalse(p.buttons["lightning"].isEnabled())      # live: niets te verversen
        from hud import sources as SRC
        SRC.reset(self.cfg)
        self.core.apply_intervals()


if __name__ == "__main__":
    unittest.main()
