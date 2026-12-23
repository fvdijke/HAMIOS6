"""6.2: meteor scatter, live MSK144 en vuurbollen (modules/meteors.py en de HUD-onderdelen)."""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import meteors as MT  # noqa: E402

U = dt.timezone.utc


class AstroTests(unittest.TestCase):

    def test_gmst_at_j2000(self):
        self.assertAlmostEqual(MT.gmst_deg(dt.datetime(2000, 1, 1, 12, tzinfo=U)), 280.4606, places=3)

    def test_perseid_radiant_highest_before_dawn_in_europe(self):
        alt = {h: MT.radiant_alt(48, 58, 52.1, 5.4, dt.datetime(2026, 8, 12, h, tzinfo=U)) for h in (20, 4, 12)}
        self.assertGreater(alt[4], 70)                       # vóór zonsopkomst bijna in het zenit
        self.assertGreater(alt[4], alt[20])
        self.assertGreater(alt[20], 0)                       # circumpolair op 52° N

    def test_southern_radiant_below_horizon_far_north(self):
        alt = MT.radiant_alt(340, -16, 70.0, 20.0, dt.datetime(2026, 7, 30, 12, tzinfo=U))
        self.assertLess(alt, 5)

    def test_sporadic_peaks_in_the_morning(self):
        morning = MT.sporadic(0.0, dt.datetime(2026, 3, 1, 6, tzinfo=U))
        evening = MT.sporadic(0.0, dt.datetime(2026, 3, 1, 18, tzinfo=U))
        self.assertAlmostEqual(morning, 1.0)
        self.assertAlmostEqual(evening, 0.2)
        # lokale zonnetijd: 90° O = 6 uur verder
        self.assertAlmostEqual(MT.sporadic(90.0, dt.datetime(2026, 3, 1, 0, tzinfo=U)), 1.0)


class ShowerTests(unittest.TestCase):

    def test_zhr_peak_and_falloff(self):
        peak = dt.datetime(2026, 12, 14, 12, tzinfo=U)
        self.assertAlmostEqual(MT.zhr_on("GEM", peak), 150)
        self.assertLess(MT.zhr_on("GEM", peak - dt.timedelta(days=4)), 50)
        self.assertLess(MT.zhr_on("GEM", peak - dt.timedelta(days=8)), 15)
        self.assertEqual(MT.zhr_on("GEM", dt.datetime(2026, 12, 25, tzinfo=U)), 0)    # buiten de periode

    def test_quadrantids_over_new_year(self):
        self.assertAlmostEqual(MT.zhr_on("QUA", dt.datetime(2027, 1, 3, 12, tzinfo=U)), 110)
        self.assertGreater(MT.zhr_on("QUA", dt.datetime(2026, 12, 31, tzinfo=U)), 0)  # al actief in december

    def test_active_and_upcoming(self):
        t = dt.datetime(2026, 8, 12, 0, tzinfo=U)
        self.assertEqual(MT.active(t)[0]["id"], "PER")
        ups = MT.upcoming(dt.datetime(2026, 12, 6, tzinfo=U), 3)
        self.assertEqual([u["id"] for u in ups], ["GEM", "URS", "QUA"])
        self.assertEqual(ups[2]["peak"].year, 2027)

    def test_no_shower_in_february(self):
        fc = MT.forecast(52.1, 5.4, dt.datetime(2026, 2, 20, 12, tzinfo=U))
        self.assertIsNone(fc["main"])
        self.assertLessEqual(fc["best_index"], MT.SPORADIC_ZHR)

    def test_forecast_rows_and_best_window(self):
        t = dt.datetime(2026, 12, 13, 15, 20, tzinfo=U)
        fc = MT.forecast(52.1, 5.4, t)
        self.assertEqual(len(fc["rows"]), 24)
        self.assertEqual(fc["rows"][0]["t"], dt.datetime(2026, 12, 13, 15, tzinfo=U))
        self.assertEqual(fc["main"]["id"], "GEM")
        self.assertEqual(fc["best_end"] - fc["best_start"], dt.timedelta(hours=3))
        self.assertIn(fc["best_level"], ("good", "excellent"))
        best = max(r["index"] for r in fc["rows"])
        self.assertGreater(best, 50)                           # Geminiden-piek: uitstekend

    def test_levels(self):
        self.assertEqual(MT.level(0), "low")
        self.assertEqual(MT.level(8), "moderate")
        self.assertEqual(MT.level(20), "good")
        self.assertEqual(MT.level(80), "excellent")

    def test_frequencies_follow_region(self):
        eu = dict((b, hz) for b, hz, _m in MT.ms_frequencies(5.0))
        us = dict((b, hz) for b, hz, _m in MT.ms_frequencies(-100.0))
        self.assertEqual(eu["2m"], 144_360_000)
        self.assertEqual(us["2m"], 144_150_000)
        self.assertEqual(us["6m"], 50_260_000)
        self.assertNotIn("4m", us)


class FeedTests(unittest.TestCase):

    @staticmethod
    def _loc(s):
        from modules.layers import _maidenhead_to_latlon
        return _maidenhead_to_latlon(s)

    def test_parse_msk_filters_dedupes_and_sorts(self):
        rep = lambda tx, rx, hz, ts, tl="JO21", rl="JO32": {          # noqa: E731
            "senderCallsign": tx, "receiverCallsign": rx, "senderLocator": tl, "receiverLocator": rl,
            "frequency": hz, "flowStartSeconds": ts, "sNR": "-3", "mode": "MSK144"}
        data = {"receptionReport": [
            rep("PA1A", "DL2B", 50_280_000, 100), rep("PA1A", "DL2B", 50_280_000, 200),   # dubbel
            rep("G3C", "F4D", 144_360_000, 150, "IO91", "JN18"),
            rep("K1E", "W2F", 14_080_000, 300),                                         # HF: geen MS
            rep("X", "Y", 50_260_000, 50, "", "JO32")]}                                 # geen locator
        out = MT.parse_msk(data, self._loc)
        self.assertEqual([(r["tx"], r["t"]) for r in out], [("PA1A", 200), ("G3C", 150)])
        self.assertEqual(out[1]["band"], "2m")
        self.assertEqual(out[0]["snr"], -3)
        self.assertGreater(out[1]["km"], 300)

    def test_msk_stats_counts_paths_near_qth(self):
        a = {"band": "6m", "tx_ll": (52.0, 5.0), "rx_ll": (48.0, 11.0)}
        b = {"band": "6m", "tx_ll": (40.0, -100.0), "rx_ll": (35.0, -90.0)}
        st = MT.msk_stats([a, b], 52.1, 5.4)
        self.assertEqual((st["total"], st["near"], st["bands"]), (2, 1, {"6m": 2}))

    def test_parse_fireballs_signs_and_units(self):
        data = {"fields": ["date", "energy", "impact-e", "lat", "lat-dir", "lon", "lon-dir", "alt", "vel"],
                "data": [["2026-09-15 11:26:13", "2.2", "0.079", "37.6", "S", "161.6", "W", "37.0", None],
                         ["2026-10-04 03:14:45", "5.4", "0.18", "41.8", "N", "73.1", "E", "26.9", "13.8"],
                         ["2026-10-05 00:00:00", "1", "0.1", None, None, None, None, None, None]]}
        fb = MT.parse_fireballs(data)
        self.assertEqual(len(fb), 2)
        self.assertEqual((fb[0]["lat"], fb[0]["lon"]), (41.8, 73.1))      # nieuwste eerst
        self.assertEqual((fb[1]["lat"], fb[1]["lon"]), (-37.6, -161.6))
        self.assertAlmostEqual(fb[0]["energy_j"], 5.4e10)
        self.assertIsNone(fb[1]["vel"])
        self.assertEqual(MT.parse_fireballs({"error": "x"}), [])


class HudMeteorTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls._patches = [mock.patch("hud.core.NoaaDataManager.refresh"), mock.patch("modules.config.save_config"),
                        mock.patch("hud.core.save_config")]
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
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        from PySide6.QtCore import QEvent
        cls.win.close()
        cls.win.deleteLater()
        cls.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        for p in cls._patches:
            p.stop()

    def _reports(self):
        import time
        now = time.time()
        return [{"tx": "PA1A", "rx": "DL2B", "tx_ll": (52.0, 5.0), "rx_ll": (48.0, 11.0), "hz": 50_280_000,
                 "band": "6m", "snr": 2, "t": now - 30, "km": 640},
                {"tx": "K1E", "rx": "W2F", "tx_ll": (40.0, -100.0), "rx_ll": (35.0, -90.0), "hz": 50_260_000,
                 "band": "6m", "snr": -5, "t": now - 1800, "km": 1100}]

    def test_space_panel_shows_shower_live_and_frequencies(self):
        self.win.dock.select("space")
        self.app.processEvents()
        panel = self.win.views["space"].meteor
        self.assertTrue(panel.isVisible())
        self.cfg.qth_lat, self.cfg.qth_lon = 52.1, 5.4
        panel.refresh(dt.datetime(2026, 12, 14, 2, tzinfo=U))
        self.assertIn("Gemini", panel.headline.text())
        self.assertNotEqual(panel.chip.text(), "")
        self.assertEqual(len(panel.chart.fc["rows"]), 24)
        self.assertEqual([b.text().split()[0] for b in panel.freq_buttons], ["6m", "4m", "2m"])
        self.core.msk_layer.set_reports(self._reports())
        self.assertIn("2", panel.live.text())
        self.assertIn("1", panel.live.text())
        panel.freq_buttons[0].click()                          # geen CAT: nette melding
        self.assertNotEqual(panel.say.text(), "")
        self.win.dock.select("map")

    def test_panel_never_overlaps(self):
        """Te weinig hoogte: minder belangrijke regels verdwijnen, nooit over elkaar heen."""
        self.win.dock.select("space")
        self.app.processEvents()
        panel = self.win.views["space"].meteor
        geo = panel.geometry()
        try:
            for w, h in ((480, 280), (550, 340), (620, 420), (420, 240)):
                panel.resize(w, h)
                self.app.processEvents()
                kids = [k for k in (panel.headline, panel.sub, panel.chart, panel.legend,
                                    panel.best, panel.live, panel.next) if k.isVisible()]
                for a, b in zip(kids, kids[1:]):
                    self.assertLess(a.geometry().bottom(), b.geometry().top(), (w, h))
                self.assertLessEqual(kids[-1].geometry().bottom(), h, (w, h))
            panel.resize(900, 700)
            self.app.processEvents()
            self.assertTrue(panel.legend.isVisible())          # ruimte genoeg: alles terug
            self.assertEqual(panel.chart.extra_tip, "")
            panel.resize(480, 280)
            self.app.processEvents()
            self.assertFalse(panel.legend.isVisible())
            self.assertNotEqual(panel.chart.extra_tip, "")     # legenda dan in de tooltip
        finally:
            panel.setGeometry(geo)
            self.win.dock.select("map")

    def test_layers_toggle_and_click_cards(self):
        m = self.core.map
        lay, fb = self.core.msk_layer, self.core.fireball_layer
        self.assertIn(lay, m._click_layers)
        self.assertIn(fb, m._click_layers)
        lay.set_reports(self._reports())
        from modules.layers import _xy
        mid = _xy(*lay.midpoint(lay.reports[0]))
        rows = lay.tooltip_at(mid.x(), mid.y(), 5)
        self.assertTrue(rows and "PA1A" in rows[0] and "MSK144" in rows[1])
        self.assertIsNone(lay.tooltip_at(0, 0, 1))
        fb.set_fireballs(MT.parse_fireballs({
            "fields": ["date", "energy", "impact-e", "lat", "lat-dir", "lon", "lon-dir", "alt", "vel"],
            "data": [["2026-10-04 03:14:45", "5.4", "0.18", "41.8", "S", "173.1", "W", "26.9", "13.8"]]}))
        q = _xy(-41.8, -173.1)
        rows = fb.tooltip_at(q.x(), q.y(), 5)
        self.assertTrue(rows and "0.18" in rows[1])
        for attr, item in (("show_msk", lay), ("show_fireballs", fb)):
            self.core.set_layer(attr, False)
            self.assertFalse(item.isVisible())
            self.core.set_layer(attr, True)
            self.assertTrue(item.isVisible())
        from hud.map_page import LAYER_GROUPS
        self.assertIn("show_msk", [a for _g, items in LAYER_GROUPS for a, _k in items])

    def test_dateline_midpoint(self):
        from hud.meteor_layers import MskLayer
        la, lo = MskLayer.midpoint({"tx_ll": (60.0, 178.0), "rx_ll": (60.0, -176.0)})
        self.assertAlmostEqual(lo, -179.0)
        self.assertAlmostEqual(la, 60.0)

    def test_sources_registered(self):
        from hud import sources as SRC
        self.assertIn("msk", SRC.BY_KEY)
        self.assertIn("fireballs", SRC.BY_KEY)
        self.assertEqual(SRC.minutes(self.cfg, "fireballs"), 24 * 60)


if __name__ == "__main__":
    unittest.main()
