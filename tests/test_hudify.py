"""Tests voor hud/hudify.py — v5-onderdelen in HUD-stijl zonder hun kleurcodes te raken."""

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QApplication, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from hud.hudify import MIN_PT, hudify, keep_hud

_app = QApplication.instance() or QApplication([])


def _panel():
    w = QWidget()
    v = QVBoxLayout(w)
    small = QLabel("klein")
    small.setFont(QFont("Segoe UI", 7))
    qss = QLabel("qss")
    qss.setStyleSheet("color: #ff0000; font-size: 7pt;")
    big = QLabel("groot")
    big.setFont(QFont("Consolas", 14))
    t = QTableWidget(1, 2)
    it = QTableWidgetItem("20m")
    it.setForeground(QColor("#00ff00"))
    it.setFont(QFont("Segoe UI", 7))
    t.setItem(0, 0, it)
    b = QPushButton("Go")
    for x in (small, qss, big, t, b):
        v.addWidget(x)
    return w, small, qss, big, t, it, b


class HudifyTests(unittest.TestCase):

    def test_fonts_raised_but_user_sizes_kept(self):
        w, small, qss, big, t, it, b = _panel()
        hudify(w)
        self.assertGreaterEqual(small.font().pointSizeF(), MIN_PT)
        self.assertIn("font-size: 9pt", qss.styleSheet())
        self.assertIn("#ff0000", qss.styleSheet())          # kleur blijft
        self.assertEqual(big.font().pointSizeF(), 14)          # groter blijft groter

    def test_table_styled_and_cell_colours_kept(self):
        w, small, qss, big, t, it, b = _panel()
        hudify(w)
        self.assertTrue(t.property("hud_done"))
        self.assertIn("transparent", t.styleSheet())
        t._hud_fix_timer.timeout.emit()                        # zoals na nieuwe data
        self.assertGreaterEqual(t.item(0, 0).font().pointSizeF(), MIN_PT)
        self.assertEqual(t.item(0, 0).foreground().color().name(), "#00ff00")

    def test_combo_popup_keeps_solid_background(self):
        # Linux: een doorzichtige uitklaplijst ligt op wit → onleesbaar (Sats → Doppler)
        from PySide6.QtWidgets import QComboBox
        w = QWidget()
        cb = QComboBox(w)
        cb.addItems(["ISS", "SO-50"])
        hudify(w)
        qss = cb.view().styleSheet()
        self.assertNotIn("transparent", qss)
        self.assertIn("#0d141b", qss)

    def test_watcher_styles_widgets_added_later(self):
        w, *_ = _panel()
        keep_hud(w)
        late = QLabel("later", w)
        late.setFont(QFont("Segoe UI", 7))
        w.layout().addWidget(late)
        _app.processEvents()
        w._hud_watcher._timer.timeout.emit()
        self.assertGreaterEqual(late.font().pointSizeF(), MIN_PT)


if __name__ == "__main__":
    unittest.main()
