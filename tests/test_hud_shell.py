"""Rooktest van de HUD-shell (offscreen): schermen wisselen, CAT-balk, indeling."""

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

if not os.environ.get("HAMIOS6_HOME"):
    # Deze test maakt vensters en de kern aan; zonder omleiding kan er naar de
    # echte config geschreven worden. Draai de tests via run_tests.py.
    raise unittest.SkipTest("run via run_tests.py (sets HAMIOS6_HOME)")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

from modules.config import AppConfig
from hud.dock import VIEWS
from hud.window import HudWindow

_app = QApplication.instance() or QApplication([])


class HudShellTests(unittest.TestCase):

    def setUp(self):
        # nooit de echte config overschrijven (closeEvent bewaart de config)
        p = mock.patch("hud.window.save_config")
        p.start()
        self.addCleanup(p.stop)
        self.cfg = AppConfig()            # CAT staat standaard uit
        self.win = HudWindow(self.cfg)
        self.win.resize(1600, 1000)
        self.win.show()
        _app.processEvents()

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        _app.processEvents()

    def test_starts_on_map_with_sharp_backdrop(self):
        self.assertEqual(self.win.current, "map")
        self.assertEqual(self.win.backdrop.mode, "sharp")

    def test_switch_all_views(self):
        for key in VIEWS:
            self.win.dock.select(key)
            self.assertEqual(self.win.current, key)
            self.assertIs(self.win.stack.currentWidget(), self.win.views[key])
            self.assertTrue(self.win.dock.buttons[key].isChecked())
        self.win.dock.select("bands")
        self.assertEqual(self.win.backdrop.mode, "blur")

    def test_catbar_hidden_on_console(self):
        self.win.dock.select("console")
        self.assertTrue(self.win.catbar.isHidden())
        self.win.dock.select("map")
        self.assertFalse(self.win.catbar.isHidden())

    def test_catbar_shows_frequency_from_cat(self):
        self.assertEqual(self.win.cat.state, "off")
        self.win.cat._from_thread.emit(28_074_000)       # zoals de poll-thread doet
        _app.processEvents()
        self.assertEqual(self.win.cat.state, "online")
        self.assertIn("28.074", self.win.catbar.freq.text())
        self.assertIn("10m", self.win.catbar.sub.text())
        self.win.cat._from_thread.emit(None)
        _app.processEvents()
        self.assertEqual(self.win.cat.state, "lost")
        self.assertEqual(self.win.catbar.freq.text(), "—")

    def test_topbar_fits_in_a_narrow_window(self):
        tb = self.win.topbar
        tb.set_update("6.99.9")
        tb.set_alert_count(12)
        tb.set_summary("SFI 142 · K 3 · 20 m open")
        tb._local_on = True
        for width in (560, 642, 900, 1400):
            tb.resize(width, tb.height())
            tb._fit()
            tb.layout().activate()
            shown = [w for w in (tb.brand, tb.update_btn, tb.chip, tb.summary, tb.search, tb.badge, tb.bell,
                                 tb.local_clock, tb.clock) if not w.isHidden()]
            for a, b in zip(shown, shown[1:]):
                self.assertLess(a.geometry().right(), b.geometry().left(), width)
            self.assertLess(shown[-1].geometry().right(), width)
            self.assertFalse(tb.clock.isHidden())
        self.assertFalse(tb.summary.isHidden())                  # wide again: everything is back
        self.assertFalse(tb.local_clock.isHidden())

    def test_layout_keeps_bars_inside_window(self):
        r = self.win.centralWidget().rect()
        for w in (self.win.topbar, self.win.catbar, self.win.dock, self.win.stack):
            self.assertTrue(r.contains(w.geometry()), w)
        self.assertFalse(self.win.topbar.geometry().intersects(self.win.catbar.geometry()))
        self.assertFalse(self.win.stack.geometry().intersects(self.win.dock.geometry()))


if __name__ == "__main__":
    unittest.main()
