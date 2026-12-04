"""6.0.11: muis op een satelliet → pop-up met AOS en LOS in QTH-tijd."""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ISS-TLE (vast, zodat de test niet van een download afhangt)
L1 = "1 25544U 98067A   26326.17166235  .00010101  00000-0  18757-3 0  9994"
L2 = "2 25544  51.6321 238.2738 0007393  52.3454 307.8204 15.49546258596247"
NOW = dt.datetime(2026, 11, 22, 12, 0, tzinfo=dt.timezone.utc)


class SatHoverTests(unittest.TestCase):

    def test_next_pass_is_running_or_coming(self):
        from modules.sat_passes import next_pass, predict_passes
        p = next_pass(L1, L2, 52.0, 5.0, NOW)
        self.assertIsNotNone(p)
        self.assertGreater(p.los, NOW)
        self.assertLess(p.aos, p.los)
        first = [q for q in predict_passes({"ISS": (L1, L2)}, 52.0, 5.0, start=NOW) if q.aos > NOW]
        if p.aos > NOW:                                   # geen lopende pass: de eerstvolgende
            self.assertEqual(p.aos.replace(microsecond=0), first[0].aos.replace(microsecond=0))

    def test_running_pass_keeps_real_aos(self):
        from modules.sat_passes import next_pass
        p = next_pass(L1, L2, 52.0, 5.0, NOW)
        mid = p.aos + (p.los - p.aos) / 2                 # midden in die pass
        q = next_pass(L1, L2, 52.0, 5.0, mid)
        self.assertLess(abs((q.aos - p.aos).total_seconds()), 5)   # echte AOS, niet 'nu'
        self.assertLess(q.aos, mid)

    def test_html_shows_aos_los_in_qth_time(self):
        from modules.i18n import tr
        from modules.mapview import sat_pass_html
        from modules.sat_passes import next_pass
        p = next_pass(L1, L2, 52.0, 5.0, NOW)
        html = sat_pass_html("ISS (ZARYA)", p, "#ff0000", 52.0, 5.0, NOW)
        self.assertIn("ISS", html)
        self.assertNotIn("ZARYA", html)                   # korte naam
        self.assertIn("AOS", html)
        self.assertIn("LOS", html)
        self.assertIn(tr("sat.hover_qth"), html)
        try:
            import zoneinfo
            from modules.header import tz_name_cached
            zn = tz_name_cached(52.0, 5.0)
            tz = zoneinfo.ZoneInfo(zn) if zn else dt.datetime.now().astimezone().tzinfo
        except Exception:
            tz = dt.datetime.now().astimezone().tzinfo
        self.assertIn(f"{p.aos.astimezone(tz):%H:%M}", html)
        self.assertIn(f"{p.los.astimezone(tz):%H:%M}", html)
        none = sat_pass_html("X", None, "#fff", 52.0, 5.0, NOW)
        self.assertIn(tr("sat.hover_none"), none)

    def test_find_sat_near(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules.layers import SatelliteLayer, _xy
        lay = SatelliteLayer()
        lay._pos_timer.stop()
        lay._path_timer.stop()
        lay._positions = {"ISS": (10.0, 20.0, 420.0), "AO-91": (-30.0, -60.0, 600.0)}
        pt = _xy(10.0, 20.0)
        self.assertEqual(lay.find_sat_near(pt.x() + 3, pt.y() - 2, 12), "ISS")
        self.assertIsNone(lay.find_sat_near(pt.x() + 200, pt.y(), 12))


class SatGlideTests(unittest.TestCase):
    """6.0.11: satellieten schuiven vloeiend tussen twee berekeningen."""

    def _layer(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules.layers import SatelliteLayer
        lay = SatelliteLayer()
        for tm in (lay._pos_timer, lay._path_timer, lay._glide_timer):
            tm.stop()
        return lay

    def test_halfway_between_two_calculations(self):
        from modules import layers as L
        lay = self._layer()
        lay._positions = {"ISS": (10.0, 20.0, 400.0)}
        lay._pos_next = {"ISS": (12.0, 24.0, 410.0)}
        lay._pos_t0 = 1000.0
        lat, lon, alt = lay.current_positions(1000.0 + L.POS_STEP_S / 2)["ISS"]
        self.assertAlmostEqual(lat, 11.0)
        self.assertAlmostEqual(lon, 22.0)
        self.assertAlmostEqual(alt, 405.0)
        self.assertEqual(lay.current_positions(1000.0)["ISS"], (10.0, 20.0, 400.0))

    def test_across_the_date_line(self):
        from modules import layers as L
        lay = self._layer()
        lay._positions = {"S": (0.0, 179.0, 500.0)}
        lay._pos_next = {"S": (0.0, -179.0, 500.0)}           # 2° oostwaarts, niet 358° terug
        lay._pos_t0 = 0.0
        _lat, lon, _alt = lay.current_positions(L.POS_STEP_S * 0.75)["S"]
        self.assertAlmostEqual(lon, -179.5)

    def test_real_orbit_glides(self):
        lay = self._layer()
        lay.set_tle({"ISS": (L1, L2)})
        lay.set_selected({"ISS"})
        import time
        end = time.monotonic() + 5                             # achtergrondronde afwachten
        while time.monotonic() < end and ("ISS" not in lay._pos_next or lay._jobs["pos"][0]):
            time.sleep(0.02)
        self.assertIn("ISS", lay._pos_next)                    # ook de plek over 10 s
        a = lay._positions["ISS"]
        b = lay._pos_next["ISS"]
        self.assertGreater(abs(a[0] - b[0]) + abs(a[1] - b[1]), 0.1)   # ISS gaat ~0,6° per 10 s


    def test_footprint_glides_with_icon(self):
        from modules import layers as L
        lay = self._layer()
        lay._selected = {"S"}
        lay._fp_sel = {"S"}
        lay._positions = {"S": (10.0, 20.0, 500.0)}
        lay._pos_next = {"S": (10.0, 22.0, 500.0)}
        import time
        lay._pos_t0 = time.monotonic() - L.POS_STEP_S / 2        # halverwege
        (name, lat, lon, rho, geom, dx, dy), = lay.footprints_now()
        self.assertAlmostEqual(lon, 21.0, places=1)               # op de tussenplek
        self.assertAlmostEqual(dx, 1.0 / 360 * L.MAP_W, delta=2)  # de vorm schuift mee
        self.assertEqual(geom[0], "normal")
        self.assertGreater(rho, 15)

    def test_footprint_redraw_only_after_half_pixel(self):
        from modules import layers as L
        lay = self._layer()
        lay._selected = {"S"}
        lay._fp_sel = {"S"}
        lay._positions = {"S": (10.0, 20.0, 500.0)}
        lay._pos_next = {"S": (10.0, 20.0, 500.0)}
        self.assertTrue(lay._fp_step())                           # eerste keer: tekenen
        v = lay._fp_version
        self.assertEqual(lay._fp_step(), [])                      # niets bewogen: niets
        lay._positions = {"S": (10.0, 20.001, 500.0)}             # minder dan een halve pixel
        lay._pos_next = dict(lay._positions)
        self.assertEqual(lay._fp_step(), [])
        lay._positions = {"S": (10.0, 21.0, 500.0)}               # wel genoeg
        lay._pos_next = dict(lay._positions)
        self.assertTrue(lay._fp_step())
        self.assertEqual(lay._fp_version, v + 1)
        lay.set_qth(52.0, 5.0)                                    # QTH anders: opnieuw (kleur)
        self.assertTrue(lay._fp_step())
        lay._fp_sel = set()
        self.assertTrue(lay._fp_step())                           # weg: oude plek wissen
        self.assertEqual(lay._fp_now, [])


class SatClickFrameTests(unittest.TestCase):
    """6.0.11: satelliet aanklikken → kader om zijn rijen in Passes."""

    def test_row_frame_marks_rows_of_one_satellite(self):
        from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem
        QApplication.instance() or QApplication([])
        from hud.sats_page import RowFrame, short_sat
        t = QTableWidget(5, 2)
        for r, n in enumerate(["ISS", "AO-91", "ISS", "SO-50", "AO-91"]):
            t.setItem(r, 0, QTableWidgetItem(n))
        f = RowFrame(t)
        self.assertEqual(f.rows(), [])
        f.set_name("ISS (ZARYA)")
        self.assertEqual(f.name, "ISS")
        self.assertEqual(f.rows(), [0, 2])
        f.set_name("")
        self.assertEqual(f.rows(), [])
        self.assertEqual(short_sat("METEOR-M2 3 (LONG NAME HERE)"), "METEOR-M2 3")

    def test_highlight_toggles_on_layer(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from modules.layers import SatelliteLayer
        lay = SatelliteLayer()
        for tm in (lay._pos_timer, lay._path_timer, lay._glide_timer):
            tm.stop()
        lay.set_highlight("ISS")
        self.assertEqual(lay.highlight, "ISS")
        lay.set_highlight("")
        self.assertEqual(lay.highlight, "")


if __name__ == "__main__":
    unittest.main()
