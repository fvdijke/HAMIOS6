"""6.0.13 (#62): is een satelliet met het oog te zien, en hoe helder (magnitude)?"""

import datetime as dt
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import sat_visibility as V                      # noqa: E402
from modules.sat_passes import R_EARTH, predict_passes        # noqa: E402

# ISS-TLE (vast, zelfde als tests/test_sat_hover.py)
L1 = "1 25544U 98067A   26326.17166235  .00010101  00000-0  18757-3 0  9994"
L2 = "2 25544  51.6321 238.2738 0007393  52.3454 307.8204 15.49546258596247"
NOW = dt.datetime(2026, 11, 22, 12, 0, tzinfo=dt.timezone.utc)
QTH = (51.58, 4.25)


class SunAndShadowTests(unittest.TestCase):

    def test_sun_altitude(self):
        from modules.propagation import sun_position
        decl, slon, _ = sun_position(NOW)
        self.assertAlmostEqual(V.sun_alt(decl, slon, NOW), 90.0, delta=0.5)      # zon in het zenit
        self.assertAlmostEqual(V.sun_alt(-decl, slon + 180, NOW), -90.0, delta=0.5)

    def test_shadow_is_a_cylinder_behind_the_earth(self):
        sun = (1.0, 0.0, 0.0)
        r = R_EARTH + 420
        self.assertTrue(V.sunlit((r, 0, 0), sun))                 # dagkant
        self.assertFalse(V.sunlit((-r, 0, 0), sun))               # recht erachter: schaduw
        self.assertTrue(V.sunlit((-100, 0, R_EARTH + 50), sun))   # erachter maar naast de aarde

    def test_magnitude_formula(self):
        self.assertAlmostEqual(V.magnitude(-1.8, 1000, math.pi / 2), -1.8, places=6)
        self.assertLess(V.magnitude(-1.8, 500, math.pi / 2), -1.8)          # dichterbij: helderder
        self.assertLess(V.magnitude(-1.8, 1000, 0.2), -1.8)                # voller verlicht: helderder
        self.assertGreater(V.magnitude(-1.8, 1000, 3.0), 2.0)              # tegenlicht: zwak

    def test_standard_magnitudes(self):
        self.assertEqual(V.std_mag("ISS (ZARYA)", L1), -1.8)                # NORAD-nummer
        self.assertEqual(V.std_mag("ISS"), -1.8)
        self.assertEqual(V.std_mag("STARLINK-1234"), 5.0)
        self.assertIsNone(V.std_mag("MISSIONSAT"))                          # geen 'ISS' midden in een naam
        self.assertIsNone(V.std_mag("AO-07", "1 07530U 74089B ..."))

    def test_fmt_mag_uses_minus_sign(self):
        self.assertIn("−", V.fmt_mag(-2.14))
        self.assertTrue(V.fmt_mag(-2.14).endswith("1"))


class PassVisibilityTests(unittest.TestCase):

    def setUp(self):
        self.passes = predict_passes({"ISS": (L1, L2)}, *QTH, start=NOW, hours=36)
        V.annotate(self.passes, {"ISS": (L1, L2)}, *QTH)

    def test_daylight_passes_are_not_visible(self):
        day = [p for p in self.passes if V.sun_alt(*QTH, p.tca) > 0]
        self.assertTrue(day)
        for p in day:
            self.assertIs(p.vis, False)

    def test_evening_pass_visible_and_bright(self):
        vis = [p for p in self.passes if p.vis]
        self.assertTrue(vis, "in november moet de ISS 's avonds te zien zijn")
        for p in vis:
            self.assertTrue(p.aos <= p.vis.start <= p.vis.end <= p.los)
            self.assertLessEqual(V.sun_alt(*QTH, p.vis.start), V.SUN_MAX_ALT)
            self.assertIsNotNone(p.vis.mag)
            self.assertLess(p.vis.mag, 3.0)
        self.assertLess(min(p.vis.mag for p in vis), -1.0)     # hoge avondpass: helderder dan Sirius-ish

    def test_seen_now_reasons(self):
        p = next(p for p in self.passes if p.vis)
        s = V.seen_at(L1, L2, *QTH, p.vis.start, -1.8)
        self.assertTrue(s.visible)
        self.assertEqual(s.reason, "")
        p_day = next(p for p in self.passes if p.vis is False and V.sun_alt(*QTH, p.tca) > 0)
        s = V.seen_at(L1, L2, *QTH, p_day.tca, -1.8)
        self.assertFalse(s.visible)
        self.assertEqual(s.reason, "low" if s.el < V.MIN_EL else "day")

    def test_hover_text(self):
        from modules.i18n import tr
        from modules.mapview import _sat_vis_html
        tz = dt.timezone.utc
        p = next(p for p in self.passes if p.vis)
        html = _sat_vis_html(p, None, tz)
        self.assertIn("✦", html)
        self.assertIn(f"{p.vis.start:%H:%M}", html)
        self.assertIn(V.fmt_mag(p.vis.mag), html)
        q = next(p for p in self.passes if p.vis is False)
        self.assertIn(tr("sat.vis_pass_no"), _sat_vis_html(q, None, tz))
        now = V.seen_at(L1, L2, *QTH, p.vis.start, -1.8)        # nu boven de horizon en te zien
        self.assertIn(tr("sat.vis_now"), _sat_vis_html(p, now, tz))


class PassesColumnTests(unittest.TestCase):

    def test_visible_column_shows_magnitude(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules.extra_panels import SatPassesWidget
        w = SatPassesWidget()
        t = w._table
        self.assertEqual(t.columnCount(), 7)
        passes = predict_passes({"ISS": (L1, L2)}, *QTH, start=NOW, hours=36)
        V.annotate(passes, {"ISS": (L1, L2)}, *QTH)
        t.setRowCount(len(passes))
        for r, p in enumerate(passes):
            w._set_vis(t, r, p)
        for r, p in enumerate(passes):
            txt = t.item(r, 6).text()
            if p.vis:
                self.assertEqual(txt, f"✦ {V.fmt_mag(p.vis.mag)}")
                self.assertTrue(t.item(r, 6).toolTip())
            else:
                self.assertEqual(txt, "")
        w.deleteLater()


if __name__ == "__main__":
    unittest.main()
