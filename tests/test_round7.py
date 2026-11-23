"""Ronde 7: radar in QTH-tijd, zonnevlekken, notities, beam view, laatst gehoord."""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class LogicTests(unittest.TestCase):

    def test_sun_summary_uses_last_day_with_spots(self):
        from hud.sun_panel import summarize
        regions = [
            {"observed_date": "2026-11-22", "region": 1, "number_spots": 5, "area": 120, "m_flare_probability": 20},
            {"observed_date": "2026-11-22", "region": 2, "number_spots": 3, "area": 300, "x_flare_probability": 5},
            {"observed_date": "2026-11-23", "region": 1, "number_spots": None, "area": None},
        ]
        s = summarize(regions)
        self.assertEqual(s["date"], "2026-11-22")
        self.assertEqual((s["count"], s["spots"]), (2, 8))
        self.assertEqual(s["regions"][0]["region"], 2)            # grootste eerst
        self.assertEqual((s["m_prob"], s["x_prob"]), (20, 5))
        self.assertEqual(summarize([])["count"], 0)

    def test_ago(self):
        from hud.console_page import _ago
        self.assertEqual(_ago(""), "—")
        now = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)
        self.assertEqual(_ago(now.strftime("%H:%M")), "5 min")


class WidgetTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_radar_follows_qth_time(self):
        from hud.bands_page import BandRadar
        r = BandRadar()
        r.off = 1                                                  # CET
        r.tz = dt.timezone(dt.timedelta(hours=1))
        grid = {"20m": [0] * 24}
        grid["20m"][11] = 90                                       # 11 UTC
        r.set_data(grid, dt.datetime(2026, 11, 23, 11, 30, tzinfo=dt.timezone.utc), 20.0, 3.0)
        # vakje 12 (QTH-tijd) = 11 UTC
        self.assertEqual(r.grid["20m"][(12 - r.off) % 24], 90)
        r.deleteLater()

    def test_beam_sectors_from_workable(self):
        from hud import console_model as CM
        from hud.console_page import BeamSectorView
        v = BeamSectorView()
        items = [CM.Workable("A", 0, 0, 14074, "20m", 80, 292, 7000),
                 CM.Workable("B", 0, 0, 14074, "20m", 40, 295, 7000),
                 CM.Workable("C", 0, 0, 7074, "40m", 60, 10, 1000)]
        v.set_items(items)
        self.assertEqual(v.sectors[285], 80)                       # beste kans in de sector
        self.assertEqual(v.sectors[0], 60)
        self.assertEqual(v.labels.get(285, None), "")              # land komt uit entity (hier leeg)
        items[0].entity = "United States"
        v.set_items(items)
        self.assertEqual(v.labels[285], "United States")
        self.assertEqual(len(v.dots), 3)                           # stations op hun echte plek
        v.set_heading(290)
        v.set_target(292)
        self.assertEqual((v.heading, v.target), (290.0, 292.0))
        v.grab()                                                   # tekent zonder fouten
        v.deleteLater()

    def test_notes_saved_in_config(self):
        from unittest import mock
        from modules.config import AppConfig
        from hud.listen_common import SelectedPanel
        cfg = AppConfig()
        core = mock.Mock()
        core.cfg = cfg
        with mock.patch("hud.listen_common.save_config"):
            p = SelectedPanel(core)
            p.notes.setPlainText("4625 UVB-76 sterk")
            p._save_notes()
            p.set_detail({"big": "5000 kHz", "name": "WWV", "tunes": []})
            p._stamp()
        self.assertIn("UVB-76", cfg.listen_notes)
        self.assertIn("5000 kHz · WWV", p.notes.toPlainText())
        p.deleteLater()


if __name__ == "__main__":
    unittest.main()
