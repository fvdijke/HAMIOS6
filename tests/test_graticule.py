"""Graticule: aan/uit, hoofd- en sublijnen, kleur, dikte en dekking."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class GraticuleTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_main_lines_always_thicker_than_sub_lines(self):
        from modules.mapview import GraticuleItem
        g = GraticuleItem()
        g.set_style("#FFFFFF", 1.0, 2.0, 80)          # sub dikker gevraagd
        self.assertLess(g._sub_width, g._width)
        g.set_style("#FFFFFF", 2.0, 0.6, 80)
        self.assertEqual(g._sub_width, 0.6)

    def test_colour_and_opacity(self):
        from modules.mapview import GraticuleItem
        g = GraticuleItem()
        g.set_style("#9AA7B4", 1.0, 0.6, 50)
        self.assertEqual(g._line.name(), "#9aa7b4")
        self.assertEqual(g._line.alpha(), 127)
        self.assertLess(g._sub_col.alpha(), g._line.alpha())   # sublijnen lichter
        g.set_style("geen-kleur", 1.0, 0.6, 50)                  # ongeldig: standaardblauw
        self.assertTrue(g._line.isValid())

    def test_steps(self):
        from modules.mapview import GraticuleItem
        g = GraticuleItem()
        g.set_step(45)
        self.assertEqual(g._step, 45)
        g.set_sub(10)
        self.assertEqual(g._sub, 10)
        g.set_sub(0)
        self.assertEqual(g._sub, 0)

    def test_settings_fields_and_colours(self):
        from hud import settings_schema as SS
        from hud.strings import t
        attrs = {f.attr: f for tab in SS.build() for sec in tab.sections for f in sec.fields}
        for a in ("show_grat", "grat_step", "grat_sub", "grat_color", "grat_width",
                  "grat_sub_width", "grat_opacity"):
            self.assertIn(a, attrs)
        for a in ("grat_step", "grat_sub", "grat_color", "grat_width"):
            self.assertEqual(attrs[a].enabled_if, "show_grat")
        labels = [lbl for _v, lbl in SS.GRAT_COLORS]
        for key in ("6:col.lightgrey", "6:col.grey", "6:col.darkgrey", "6:col.black"):
            self.assertIn(key, labels)
            self.assertNotEqual(t(key[2:]), key[2:])               # vertaald


if __name__ == "__main__":
    unittest.main()
