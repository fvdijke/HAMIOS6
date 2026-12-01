"""Vaste kleur per satelliet: icoon, baan en footprint; groen alleen als de QTH erin ligt."""

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

from modules import sat_colors

_app = QApplication.instance() or QApplication([])


class AssignTests(unittest.TestCase):

    def test_no_green_in_palette(self):
        from PySide6.QtGui import QColor
        for h in sat_colors.HEXES:
            c = QColor(h)
            hue = c.hsvHue()
            # groen (~80–160°) is gereserveerd voor "QTH in de footprint"
            self.assertFalse(80 <= hue <= 160 and c.saturation() > 60, h)
        self.assertEqual(len(set(sat_colors.HEXES)), 8)

    def test_existing_colors_stay_when_list_changes(self):
        a = sat_colors.assign(["ISS", "SO-50"], {})
        b = sat_colors.assign(["AO-91", "ISS", "SO-50"], a)
        self.assertEqual(a["ISS"], b["ISS"])
        self.assertEqual(a["SO-50"], b["SO-50"])
        self.assertEqual(len({b["AO-91"], b["ISS"], b["SO-50"]}), 3)   # nieuwe krijgt een vrije kleur

    def test_own_choice_kept_and_invalid_dropped(self):
        out = sat_colors.assign(["ISS", "SO-50"], {"ISS": "#5A8CFF", "SO-50": "#00ff00"})
        self.assertEqual(out["ISS"], "#5a8cff")
        self.assertNotEqual(out["SO-50"], "#00ff00")                    # groen/onbekend: nieuwe kleur
        self.assertIn(out["SO-50"], sat_colors.HEXES)

    def test_unfollowed_keep_their_color_for_later(self):
        out = sat_colors.assign(["SO-50"], {"ISS": "#ff6464"})
        self.assertEqual(out["ISS"], "#ff6464")


class FootprintColorTests(unittest.TestCase):

    def _pixel(self, color, sat=(0.0, 100.0), qth=(52.0, 5.0)):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QImage, QPainter
        from modules.layers import _draw_footprint, _xy, _FP_CACHE
        _FP_CACHE.clear()
        from modules.mapview import MAP_W, MAP_H
        img = QImage(int(MAP_W), int(MAP_H), QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.black)
        p = QPainter(img)
        _draw_footprint(p, sat[0], sat[1], 20.0, qth[0], qth[1], 1.0, color)
        p.end()
        pt = _xy(*sat)
        return QColor(img.pixel(int(pt.x()), int(pt.y())))

    def test_footprint_uses_satellite_color(self):
        from PySide6.QtGui import QColor
        c = self._pixel(QColor("#5a8cff"))                               # blauw, QTH ver weg
        self.assertGreater(c.blue(), c.red())
        self.assertGreater(c.blue(), c.green())

    def test_footprint_green_when_qth_inside(self):
        from PySide6.QtGui import QColor
        c = self._pixel(QColor("#5a8cff"), sat=(52.0, 5.0))             # QTH in het midden
        self.assertGreater(c.green(), c.blue())
        self.assertGreater(c.green(), c.red())


class DialogTests(unittest.TestCase):

    def _dlg(self):
        from types import SimpleNamespace
        from modules.sat_dialog import SatelliteDialog
        cfg = SimpleNamespace(sat_colors={"ISS": "#ff6464"}, sat_selected=[], sat_path=[], sat_fp=[],
                              sat_back_h=1, sat_fwd_h=1, sat_filter_sel=False)
        from unittest import mock
        with mock.patch("modules.sat_dialog.load_tle_cache", return_value={}), \
             mock.patch("modules.sat_dialog.save_geom"), mock.patch("modules.sat_dialog.restore_geom"):
            d = SatelliteDialog(["ISS", "SO-50"], [], ["ISS"], cfg=cfg)
        d._tle_data = {"Amateur": [["ISS", "1", "2"], ["SO-50", "1", "2"], ["AO-91", "1", "2"]]}
        d._populate_tree()
        return d, cfg

    def test_colors_assigned_and_swatch_only_for_followed(self):
        d, _ = self._dlg()
        self.assertEqual(d._colors["ISS"], "#ff6464")                   # eigen keuze blijft
        self.assertIn(d._colors["SO-50"], sat_colors.HEXES)
        self.assertFalse(d._find_item("ISS").icon(4).isNull())
        self.assertTrue(d._find_item("AO-91").icon(4).isNull())         # niet gevolgd: geen blokje

    def test_set_color_emits_and_saves(self):
        from unittest import mock
        d, cfg = self._dlg()
        got = []
        d.live_colors_changed.connect(got.append)
        d.set_color("ISS", "#5a8cff")
        d.set_color("ISS", "#00ff00")                                   # niet in het palet: genegeerd
        self.assertEqual(got[-1]["ISS"], "#5a8cff")
        self.assertEqual(len(got), 1)
        with mock.patch("modules.config.save_config"):
            d._save_state()
        self.assertEqual(cfg.sat_colors["ISS"], "#5a8cff")

    def test_follow_new_satellite_gets_color(self):
        from PySide6.QtCore import Qt
        d, _ = self._dlg()
        got = []
        d.live_colors_changed.connect(got.append)
        d._find_item("AO-91").setCheckState(1, Qt.CheckState.Checked)
        self.assertIn("AO-91", got[-1])
        self.assertFalse(d._find_item("AO-91").icon(4).isNull())


if __name__ == "__main__":
    unittest.main()
