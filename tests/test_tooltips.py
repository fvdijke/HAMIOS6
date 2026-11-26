"""Tooltips zijn overal leesbaar (donker vlak, lichte tekst), ook op doorzichtige HUD-panelen."""

import os
import sys
import time
import unittest

_KEEP: list = []          # kaarten leven door tot het einde (zoals in het programma)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _visible_tip():
    from PySide6.QtWidgets import QApplication
    tips = [t for t in QApplication.topLevelWidgets()
            if t.metaObject().className() == "QTipLabel" and t.isVisible()]
    return tips[0] if tips else None


class TooltipTests(unittest.TestCase):

    def test_tooltip_on_transparent_panel_is_readable(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QHelpEvent
        from PySide6.QtWidgets import QApplication, QPushButton, QToolTip, QWidget
        app = QApplication.instance() or QApplication([])
        from hud.tooltips import install
        install(app)
        host = QWidget()
        host.setStyleSheet("QWidget { background: transparent; color: #000000; }")   # zoals HUD-panelen
        b = QPushButton("Tune", host)
        b.setToolTip("Tuning needs CAT")
        host.resize(200, 80)
        host.show()
        app.processEvents()
        c = b.rect().center()
        QApplication.sendEvent(b, QHelpEvent(QEvent.Type.ToolTip, c, b.mapToGlobal(c)))
        end = time.time() + 2
        while _visible_tip() is None and time.time() < end:
            app.processEvents()
        tip = _visible_tip()
        self.assertIsNotNone(tip)
        self.assertEqual(tip.text(), "Tuning needs CAT")
        img = tip.grab().toImage()
        bg = img.pixelColor(3, img.height() // 2)
        self.assertEqual(bg.alpha(), 255)                        # niet doorzichtig
        self.assertLess(bg.lightness(), 60)                      # donker vlak
        lights = [img.pixelColor(x, y).lightness() for x in range(img.width()) for y in range(img.height())]
        self.assertGreater(max(lights), 180)                     # lichte tekst
        QToolTip.hideText()
        host.close()

    def test_map_still_blocks_its_own_tooltips(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtCore import QEvent, QPoint
        from PySide6.QtGui import QHelpEvent
        from PySide6.QtWidgets import QApplication
        from hud.map_canvas import StyledMapView
        app = QApplication.instance() or QApplication([])
        from hud.tooltips import install
        install(app)
        m = StyledMapView()
        m.resize(400, 200)
        m.show()
        app.processEvents()
        vp = m.viewport()
        handled = QApplication.sendEvent(vp, QHelpEvent(QEvent.Type.ToolTip, QPoint(50, 50), vp.mapToGlobal(QPoint(50, 50))))
        self.assertTrue(handled)                                 # afgevangen door de kaart (geen losse tooltips)
        m.hide()
        _KEEP.append(m)        # niet opruimen tijdens de testrun: eigen threads/timers kunnen nog lopen


if __name__ == "__main__":
    unittest.main()
