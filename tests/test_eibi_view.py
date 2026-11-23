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

    def _view(self):
        from unittest import mock
        from PySide6.QtWidgets import QWidget
        from modules.config import AppConfig
        cfg = AppConfig()
        core = mock.Mock()
        core.cfg = cfg
        core.tune.return_value = (None, "")
        host = QWidget()
        with mock.patch("hud.eibi_view.save_config"), mock.patch("modules.eibi_dialog._load_cache", return_value=[]):
            v = EV.EibiView(core, side_parent=host)
        v.list.set_rows(ROWS)
        self._keep = (v, host)
        return v, cfg, core, host

    def tearDown(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        keep = getattr(self, "_keep", None)
        if keep:
            v, host = keep
            v.side.setParent(None)
            for w in (v.side, v, host):
                w.deleteLater()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self._keep = None

    def test_filter_on_air_and_search(self):
        from unittest import mock
        v, cfg, _core, _h = self._view()
        with mock.patch("hud.eibi_view.save_config"):
            v.list.on_air.setChecked(False)
        self.assertEqual(v.list.model.rowCount(), 3)
        v.list.search.setText("greece")
        v.list.apply_filter()
        self.assertEqual([r.station for r in v.list.model.recs], ["Voice of Greece"])

    def test_favourite_toggle_and_tune_without_cat(self):
        from unittest import mock
        v, cfg, core, _h = self._view()
        r = v.list.all[0]
        v.side.set_rec(r)
        with mock.patch("hud.eibi_view.save_config"):
            v.side._toggle_fav()
        self.assertEqual(cfg.listen_favorites, [{"khz": 5000.0, "name": "WWV", "mode": "AM"}])
        v._tune(r)
        core.tune.assert_called_with(5000000, "AM")
        self.assertTrue(v.side.msg.text())                 # nette melding zonder radio
        with mock.patch("hud.eibi_view.save_config"):
            v.side._toggle_fav()
        self.assertEqual(cfg.listen_favorites, [])


if __name__ == "__main__":
    unittest.main()
