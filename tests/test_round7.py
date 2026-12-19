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

    def test_briefing_tune_button_turns_green_when_tuned(self):
        from types import SimpleNamespace
        from hud.map_page import RecRow
        from hud import listen_common as LC
        from hud.strings import t as t_
        rows = [RecRow(), RecRow()]
        rows[0].set_rec(SimpleNamespace(band="20m", mode="FT8", freq_khz=14074.0, region="EU", eff=0.8, pct=80,
                                        obs=3, until=None, confidence="model"))
        rows[1].set_rec(SimpleNamespace(band="40m", mode="FT8", freq_khz=7074.0, region="EU", eff=0.6, pct=60,
                                        obs=1, until=None, confidence="model"))
        card = SimpleNamespace(rows=rows)
        from hud.map_page import BriefingCard
        LC.set_tuned(14074000)
        BriefingCard.sync_tuned(card)
        self.assertEqual(rows[0].tune.text(), t_("con.tuned"))
        self.assertIn("background: " + __import__("hud.style", fromlist=["GREEN"]).GREEN, rows[0].tune.styleSheet())
        self.assertEqual(rows[1].tune.text(), t_("brief.tune"))
        LC.set_tuned(None)
        BriefingCard.sync_tuned(card)
        self.assertEqual(rows[0].tune.text(), t_("brief.tune"))
        for r in rows:
            r.deleteLater()

    def test_every_tune_button_shows_tuned(self):
        from PySide6.QtWidgets import QPushButton
        from hud import tuned as TU
        from hud import listen_common as LC
        from hud.strings import t as t_
        LC.set_tuned(None)
        hz = [14074000]
        big = QPushButton(t_("con.tune") + " 14.074 MHz FT8")
        big.setStyleSheet("QPushButton { background: orange; }")
        small = QPushButton("6m  50.280")
        TU.mark(big, lambda: hz[0])
        TU.mark(small, lambda: 50280000)
        LC.set_tuned(14074000)                                            # radio tuned there
        self.assertEqual(big.text(), t_("con.tuned") + " 14.074 MHz FT8")
        self.assertIn("background: " + __import__("hud.style", fromlist=["GREEN"]).GREEN, big.styleSheet())
        self.assertFalse(TU.is_on(small))
        self.assertEqual(small.text(), "6m  50.280")
        big.setText(t_("con.tune") + " 7.074 MHz FT8")                   # owner shows another station
        hz[0] = 7074000
        TU.refresh(big)
        self.assertEqual(big.text(), t_("con.tune") + " 7.074 MHz FT8")
        self.assertTrue(big.styleSheet().startswith("QPushButton { background: orange; }"))
        LC.set_tuned(50280000)
        self.assertIn(t_("con.tuned"), small.text())
        LC.set_tuned(None)
        self.assertEqual(small.text(), "6m  50.280")
        big.deleteLater()
        small.deleteLater()

    def test_notes_follow_the_frequency(self):
        from unittest import mock
        from modules.config import AppConfig
        from hud.listen_common import SelectedPanel
        cfg = AppConfig()
        cfg.listen_notes = "algemeen"
        core = mock.Mock()
        core.cfg = cfg
        ft8 = {"big": "5.357 MHz", "name": "FT8 · 60m", "tunes": [("Tune", 5357000, "FT8")]}
        ft4 = {"big": "3.575 MHz", "name": "FT4 · 80m", "tunes": [("Tune", 3575000, "FT4")]}
        with mock.patch("hud.listen_common.save_config"):
            p = SelectedPanel(core)
            self.assertEqual(p.notes.toPlainText(), "algemeen")          # nothing picked: general notes
            p.set_detail(ft4)
            self.assertEqual(p.notes.toPlainText(), "")
            self.assertIn("3575 KHZ", p.notes_cap.text())
            p.notes.setPlainText("wel signaal, geen decoding")           # typed, not yet saved (timer)
            p.set_detail(ft8)                                             # other frequency: saved first
            self.assertEqual(p.notes.toPlainText(), "")
            self.assertEqual(cfg.listen_notes_by["3575"], "wel signaal, geen decoding")
            p.notes.setPlainText("60m stil")
            p.set_detail(dict(ft8))                                       # same frequency again: text stays
            self.assertEqual(p.notes.toPlainText(), "60m stil")
            p.set_detail(ft4)
            self.assertEqual(p.notes.toPlainText(), "wel signaal, geen decoding")
            self.assertEqual(cfg.listen_notes_by["5357"], "60m stil")
            p.set_detail(None)
            self.assertEqual(p.notes.toPlainText(), "algemeen")
        p.deleteLater()


if __name__ == "__main__":
    unittest.main()
