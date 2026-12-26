"""The opened list of every dropdown is dark, solid and wide enough (6.12.0 had white ones)."""

import os
import re
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if not os.environ.get("HAMIOS6_HOME"):
    raise unittest.SkipTest("run via run_tests.py (sets HAMIOS6_HOME)")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication, QComboBox, QWidget

_app = QApplication.instance() or QApplication([])


class DropdownTests(unittest.TestCase):
    def setUp(self):
        from hud.checks import CHECK_QSS
        from hud.movable import _install_front_filter
        self._before = _app.styleSheet()
        _app.setStyleSheet(CHECK_QSS)
        _install_front_filter()

    def tearDown(self):
        _app.setStyleSheet(self._before)

    def _open(self, combo):
        combo.showPopup()
        _app.processEvents()
        box = combo.view().parentWidget()
        im = box.grab().toImage()
        fits = combo.view().viewport().width() >= combo.view().sizeHintForColumn(combo.modelColumn())
        combo.hidePopup()
        px = [im.pixelColor(x, y) for x in range(2, im.width() - 2, 3) for y in range(2, im.height() - 2, 2)]
        return sum(c.lightness() > 150 for c in px) / len(px), sorted(c.name() for c in px)[len(px) // 2], fits

    def test_plain_dropdown_is_dark_and_wide_enough(self):
        w = QWidget()
        c = QComboBox(w)
        c.addItems(["a", "a name that is much longer than the dropdown itself"] * 12)
        c.setFixedWidth(60)
        w.show()
        light, _mid, fits = self._open(c)
        self.assertLess(light, .35)
        self.assertTrue(fits)
        w.close()

    def test_antenna_designer_lists(self):
        from PySide6.QtCore import QObject, Signal
        from hud.antenna_page import AntennaPage
        from modules.config import AppConfig

        class Core(QObject):
            qth_changed = Signal()
            cfg = AppConfig()
        core = Core()
        page = AntennaPage(core)
        page.resize(1200, 760)
        page.show()
        combos = [c for c in page.findChildren(QComboBox) if c.count()]
        self.assertGreaterEqual(len(combos), 7)
        for c in combos:
            light, mid, fits = self._open(c)
            self.assertLess(light, .35, c.accessibleName())
            self.assertNotEqual(mid, "#000000", c.accessibleName())       # see-through: black in the picture
            self.assertTrue(fits, c.accessibleName())
        page.close()
        page.model.stop()

    def test_no_window_draws_its_own_mac_menu(self):
        """combobox-popup 0 stands in one place and nobody turns it back on."""
        hits = []
        for folder in ("hud", "modules"):
            for base, _d, files in os.walk(os.path.join(ROOT, folder)):
                for f in files:
                    if f.endswith(".py"):
                        with open(os.path.join(base, f), encoding="utf-8") as fh:
                            hits += [(f, m) for m in re.findall(r"combobox-popup:\s*(\d)", fh.read())]
        self.assertEqual(hits, [("checks.py", "0")])


if __name__ == "__main__":
    unittest.main()
