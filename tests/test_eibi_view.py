"""Listen/EiBi: inlezen, in de lucht, tijdbalk en favorieten."""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hud import eibi_view as EV

ROWS = [
    ["kHz:75", "Time(UTC):93", "Days:59", "ITU:49", "Station:201", "Lng:49", "Target:62", "Remarks:135"],
    ["5000", "0000-2400", "", "USA", "WWV", "E", "NAm", ""],
    ["9420", "2200-0200", "", "GRC", "Voice of Greece", "Gr", "Eu", ""],
    ["11690", "1300-1400", "67", "ARS", "Test Station", "A", "ME", ""],
]


def _utc(day, h, m=0):
    return dt.datetime(2026, 11, day, h, m, tzinfo=dt.timezone.utc)   # 23 nov 2026 = maandag


class RecTests(unittest.TestCase):

    def setUp(self):
        self.recs = EV.parse_rows(ROWS)

    def test_header_line_skipped_and_24h(self):
        self.assertEqual(len(self.recs), 3)
        wwv = self.recs[0]
        self.assertEqual((wwv.start, wwv.end), (0, 1440))
        self.assertTrue(wwv.active(_utc(23, 12)))
        self.assertEqual(wwv.segments(), [(0.0, 1.0)])

    def test_over_midnight(self):
        vog = self.recs[1]
        self.assertTrue(vog.active(_utc(23, 23, 30)))
        self.assertTrue(vog.active(_utc(24, 1, 0)))
        self.assertFalse(vog.active(_utc(23, 12)))
        self.assertEqual(len(vog.segments()), 2)

    def test_days(self):
        st = self.recs[2]                         # alleen za (6) en zo (7)
        self.assertFalse(st.active(_utc(23, 13, 30)))      # maandag
        self.assertTrue(st.active(_utc(28, 13, 30)))       # zaterdag
        txt, _c = EV.status_text(st, _utc(28, 12))
        self.assertIn("13:00", txt)


class ViewTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from unittest import mock
        from modules.config import AppConfig
        self.cfg = AppConfig()
        self.core = mock.Mock()
        self.core.cfg = self.cfg
        self.core.tune.return_value = (None, "")
        self._keep = []
        self._patch = mock.patch("hud.listen_common.save_config")
        self._patch.start()

    def tearDown(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        self._patch.stop()
        for w in self._keep:
            w.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self._keep = []

    def _eibi(self):
        from unittest import mock
        with mock.patch("hud.eibi_view.save_config"), mock.patch("modules.eibi_dialog._load_cache", return_value=[]):
            v = EV.EibiView(self.core)
        v.list = v                                       # (oude naam in deze tests)
        v.set_rows(ROWS)
        self._keep.append(v)
        return v

    def test_filter_on_air_and_search(self):
        from unittest import mock
        v = self._eibi()
        with mock.patch("hud.eibi_view.save_config"):
            v.on_air.setChecked(False)
        self.assertEqual(v.model.rowCount(), 3)
        v.search.setText("greece")
        v.apply_filter()
        self.assertEqual([r.station for r in v.model.recs], ["Voice of Greece"])

    def test_favourite_toggle_from_detail(self):
        from hud.listen_common import SelectedPanel
        v = self._eibi()
        side = SelectedPanel(self.core)
        self._keep.append(side)
        side.set_detail(EV.detail_for(v.all[0]))
        self.assertTrue(side.tune_btn.isEnabled())
        side._toggle_fav()
        self.assertEqual(self.cfg.listen_favorites,
                         [{"khz": 5000.0, "name": "WWV", "mode": "AM", "tab": "eibi"}])
        got = []
        side.tune.connect(lambda hz, mode, what: got.append((hz, mode)))
        side._tune(0)
        self.assertEqual(got, [(5000000, "AM")])
        side._toggle_fav()
        self.assertEqual(self.cfg.listen_favorites, [])

    def test_spy_view_detail_has_all_frequencies(self):
        from hud.listen_views import SpyView
        v = SpyView(self.core)
        self._keep.append(v)
        self.assertGreater(v.model.rowCount(), 10)
        v.active_only.setChecked(True)
        self.assertTrue(all(r["_active"] for r in v.model.rows))
        r = next(r for r in v.all if len(r["_freqs"]) >= 2)
        d = v.detail(r)
        self.assertEqual(len(d["tunes"]), len(r["_freqs"]))
        self.assertIn(d["tunes"][0][2], ("AM", "USB", "CW", "FM"))
        self.assertIsNotNone(v.find(d["fav"]))

    def test_columns_resize_move_and_remember(self):
        from PySide6.QtWidgets import QHeaderView
        from hud.listen_views import DigitalView
        v = DigitalView(self.core)
        self._keep.append(v)
        hh = v.table.horizontalHeader()
        self.assertTrue(hh.sectionsMovable())
        self.assertTrue(hh.stretchLastSection())
        for i in range(hh.count()):
            self.assertEqual(hh.sectionResizeMode(i), QHeaderView.ResizeMode.Interactive)
        band = v.COLS.index("band")
        hh.resizeSection(band, 150)                              # alleen deze kolom verandert
        self.assertEqual(hh.sectionSize(band), 150)
        tune = v.COLS.index("tune")
        hh.moveSection(hh.visualIndex(tune), 0)                  # Tune naar voren
        v.table._width_timer.timeout.emit()                      # bewaren (anders na 0,6 s)
        saved = self.cfg.listen_col_widths
        self.assertEqual(saved["digital:order"][0], "tune")
        self.assertEqual(saved["digital"]["band"], 150)
        v2 = DigitalView(self.core)                              # opnieuw openen: zelfde indeling
        self._keep.append(v2)
        hh2 = v2.table.horizontalHeader()
        self.assertEqual(hh2.logicalIndex(0), tune)
        self.assertEqual(hh2.sectionSize(band), 150)

    def test_digital_view_filter_and_mode(self):
        from hud.listen_views import DigitalView
        v = DigitalView(self.core)
        self._keep.append(v)
        v.band.setCurrentIndex(v.band.findData("20m"))
        v.mode.setCurrentIndex(v.mode.findData("FT8"))
        self.assertTrue(v.model.rows)
        self.assertTrue(all(r["band"] == "20m" and r["mode"] == "FT8" for r in v.model.rows))
        d = v.detail(v.model.rows[0])
        self.assertEqual(d["tunes"][0][2], "FT8")             # radio krijgt de datamode
        self.assertEqual(d["tunes"][0][1], 14074000)


if __name__ == "__main__":
    unittest.main()
