"""'Alleen kustlijnen': de lijnen liggen boven nacht, grijze lijn en weer (één beeld op 0.75)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])

BAKED_Z = 0.75      # modules/mapview.py: _baked (weer, nacht, grijze lijn, propagatie, D-RAP, aurora)


class CoastOrderTests(unittest.TestCase):

    def test_vector_style_above_night(self):
        from hud.coast import CoastLayer
        c = CoastLayer()
        c.set_style("vector")
        self.assertGreater(c.zValue(), BAKED_Z)
        self.assertLess(c.zValue(), 1)                 # onder alle andere lagen (≥ 1)

    def test_photo_styles_below_night(self):
        from hud.coast import CoastLayer
        c = CoastLayer()
        for style in ("classic", "satellite", "relief", "dark"):
            c.set_style(style)
            self.assertLess(c.zValue(), BAKED_Z, style)
        c.set_style("vector")
        c.set_style("classic")                         # terug van 'alleen kustlijnen'
        self.assertLess(c.zValue(), BAKED_Z)

    def test_baked_layer_is_at_075(self):
        import inspect
        import modules.mapview as mv
        self.assertIn("self._baked.setZValue(0.75)", inspect.getsource(mv))


if __name__ == "__main__":
    unittest.main()
