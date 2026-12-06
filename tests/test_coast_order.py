"""Kustlijnen en eilandstipjes liggen in elke stijl boven nacht, grijze lijn en weer
(één beeld op 0.75); een landvulling blijft eronder."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])

BAKED_Z = 0.75      # modules/mapview.py: _baked (weer, nacht, grijze lijn, propagatie, D-RAP, aurora)


class CoastOrderTests(unittest.TestCase):

    def test_lines_above_night_in_every_style(self):
        from hud.coast import CoastLayer
        c = CoastLayer()
        for style in ("vector", "classic", "satellite", "relief", "dark", "light", "contrast"):
            c.set_style(style)
            self.assertGreater(c.lines.zValue(), BAKED_Z, style)    # lijnen boven nacht
            self.assertLess(c.lines.zValue(), 1, style)             # onder alle andere lagen (≥ 1)
            self.assertLess(c.zValue(), BAKED_Z, style)             # landvulling onder nacht

    def test_lines_follow_scene_and_visibility(self):
        from PySide6.QtWidgets import QGraphicsScene
        from hud.coast import CoastLayer
        sc = QGraphicsScene()
        c = CoastLayer()
        sc.addItem(c)
        self.assertIs(c.lines.scene(), sc)
        c.setVisible(False)
        self.assertFalse(c.lines.isVisible())
        c.setVisible(True)
        self.assertTrue(c.lines.isVisible())
        sc.removeItem(c)
        self.assertIsNone(c.lines.scene())

    def test_baked_layer_is_at_075(self):
        import inspect
        import modules.mapview as mv
        self.assertIn("self._baked.setZValue(0.75)", inspect.getsource(mv))


if __name__ == "__main__":
    unittest.main()
