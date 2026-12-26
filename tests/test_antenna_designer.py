"""Antenna Designer: the calculations against known values, the lists, and every screen in four languages."""

import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if not os.environ.get("HAMIOS6_HOME"):
    raise unittest.SkipTest("run via run_tests.py (sets HAMIOS6_HOME)")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.antenna import analysis as A
from modules.antenna import cables as CB
from modules.antenna import designs as D
from modules.antenna.refs import REFS


class PhysicsTests(unittest.TestCase):
    def _res(self, kind, band, **kw):
        from hud.antenna_model import DEFAULTS, analyse
        st = dict(DEFAULTS, kind=kind, band=band, **kw)
        lo, hi = D.bands(1)[band]
        st.setdefault("f", (lo + hi) / 2)
        st["f"] = kw.get("f", round((lo + hi) / 2, 3))
        st["h"] = kw.get("h", D.default_height(kind, st["f"]))
        return analyse(st)

    def test_dipole_half_wave_high(self):
        r = self._res("dipole", "20m", f=14.175, h=10.6)
        self.assertAlmostEqual(r.gain, 7.4, delta=.4)                 # NEC over average ground: about 7.4 dBi at 28 degrees
        self.assertAlmostEqual(r.el, 28, delta=2)
        self.assertLess(abs(r.z.imag), 8)                             # cut to resonance
        self.assertTrue(55 < r.z.real < 90)

    def test_yagi_has_gain_and_a_quiet_back(self):
        r = self._res("yagi", "20m", f=14.175, h=10.6)
        self.assertGreater(r.gain, 11)
        self.assertGreater(r.front_back(), 15)

    def test_yagi_of_every_size(self):
        """More elements: more gain and a longer boom; it stays quiet behind, and a hairpin can match it."""
        last = boom = 0
        for n in range(2, 13):
            r = self._res("yagi", "10m", f=28.4, h=10.6, elements=n)
            parts = [q for q in r.d.parts if q.role != "boom"]
            self.assertEqual((len(r.d.wires), len(parts)), (n, n))
            self.assertEqual([q.at for q in parts], sorted(q.at for q in parts))      # listed as they sit on the boom
            self.assertGreater(r.gain, last + .1, n)
            self.assertGreater(r.d.parts[-1].m, boom)
            self.assertGreater(r.front_back(), 7 if n == 2 else 14, n)
            self.assertTrue(15 < r.z.real < 60, (n, r.z))
            self.assertLess(abs(r.z.imag), 3)
            last, boom = r.gain, r.d.parts[-1].m

    def test_yagi_is_as_good_on_every_band(self):
        """The thickness of the elements in wavelengths differs per band; the lengths follow it."""
        for n in (4, 5):
            g = []
            for b in ("30m", "20m", "15m", "6m", "2m", "70cm"):
                lam = D.C / sum(D.BANDS[b]) * 2
                r = self._res("yagi", b, h=round(lam, 2), elements=min(n, D.yagi_max(b)))
                g.append(r.gain)
                self.assertGreater(r.front_back(), 12, (n, b))
            self.assertLess(max(g) - min(g), .8, (n, g))

    def test_day_and_night(self):
        """By day the low bands are swallowed, at night the high ones are not sent back."""
        self.assertGreater(float(A.d_loss(3.65, 30, "day")), 12)
        self.assertLess(float(A.d_loss(14.1, 30, "day")), 6)
        self.assertEqual(float(A.d_loss(3.65, 30, "night")), 0)
        st = {(b, w): A.band_state(sum(D.BANDS[b]) / 2, w) for b in D.BANDS for w in ("day", "night")}
        self.assertEqual([st[b, "day"] for b in ("160m", "80m", "20m", "15m")], ["damped", "damped", "open", "open"])
        self.assertEqual([st[b, "night"] for b in ("80m", "40m", "20m", "15m", "10m")], ["open", "open", "fair", "closed", "closed"])

    def test_safe_distance_formula(self):
        self.assertAlmostEqual(A.safe_distance(100, 0, 28), (30 * 100) ** .5 / 28, places=2)
        self.assertAlmostEqual(A.e_limit(14.175), 300 / 14.175 ** .7, delta=.5)   # ICNIRP 2020, general public

    def test_cable_loss_matches_the_datasheet(self):
        for f, db in ((30, 2.2), (50, 2.9), (150, 5.0), (450, 8.9)):              # Times Microwave LMR-400, dB per 100 m
            self.assertAlmostEqual(CB.BY_NAME["LMR-400"].loss100(f), db, delta=.12)

    def test_cables_are_sane(self):
        self.assertEqual(len({c.name for c in CB.CABLES}), len(CB.CABLES))
        for c in CB.CABLES:
            self.assertTrue(.6 < c.vf < 1, c.name)
            self.assertLess(c.loss100(14), c.loss100(145), c.name)
            self.assertTrue(c.checked != "ok" or c.source, c.name)


class ScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        from modules.i18n import set_language
        set_language("nl")

    def test_every_key_has_a_text(self):
        """Names made up while drawing (ant.k.<antenna>, ant.m.<match> …) exist in all languages."""
        from hud.strings_antenna import ANT
        want = [f"ant.{p}.{k.key}" for k in D.KINDS for p in "kw"] + [f"ant.rx.{k.key}" for k in D.KINDS if k.group == "rx"]
        want += [f"ant.{p}.{m}" for m in D.MATCH for p in "mp"] + [f"src.ant_{k}" for k, _n, _s in REFS]
        want += [f"ant.wire.{k}" for k in D.WIRES] + [f"ant.soil.{k}" for k in D.SOILS] + [f"ant.duty.{k}" for k in A.DUTY]
        want += [f"ant.st.{k}" for k in ("open", "fair", "damped", "closed")] + ["ant.sky.day", "ant.sky.night"]
        for lang, T in ANT.items():
            for k in want:
                self.assertTrue(T.get(k), f"{lang}: {k}")

    def test_every_antenna_draws_on_every_screen(self):
        """No screen may fail, whatever the antenna; every part has a name; feet and inches too."""
        from types import SimpleNamespace as NS
        from PySide6.QtGui import QImage, QPainter
        from hud import antenna_views as V
        from hud.antenna_model import AntennaModel, Out
        from hud.strings_antenna import ANT
        from modules.i18n import set_language
        langs = ("en", "nl", "de", "fr")
        im = QImage(1300, 760, QImage.Format.Format_ARGB32_Premultiplied)
        for i, (k, n) in enumerate([(k, 3) for k in D.KINDS] + [(D.BY_KEY["yagi"], n) for n in (2, 12)]):
            set_language(langs[i % 4])
            m = AntennaModel(NS(antenna_designer={}), None)
            m.set(kind=k.key, band="10m" if n != 3 else m["band"], elements=n, unit=("m", "ft", "in")[i % 3])
            m._out = m.out = Out(dict(m.st))
            if i % 4 == 0:
                m.out.more()
            for part in m.out.d.parts:
                self.assertIn(f"ant.part.{part.key}", ANT["en"])
            m.set(sky="day" if i % 2 else "night")
            for view in (V.SceneView(m), V.ResultView(m), V.GraphView(m), V.CableInfo(m), V.MapView(m, lambda: (52., 5.)), V.ConnectView(m), V.SafetyView(m)):
                p = QPainter(im)
                try:
                    view.paint(p, 1300, 760)
                finally:
                    p.end()
            m.stop()

    def test_page_saves_opens_and_prints(self):
        from hud.antenna_model import AntennaModel, Out
        from types import SimpleNamespace as NS
        cfg = NS(antenna_designer={})
        m = AntennaModel(cfg, None)
        m.set(kind="efhw", band="40m")
        m.save_design()
        m.set(kind="yagi", band="20m")
        m.open_design(0)
        self.assertEqual((m["kind"], m["band"]), ("efhw", "40m"))
        self.assertEqual(AntennaModel(cfg, None)["kind"], "efhw")                 # kept in the config
        m.set(kind="yagi", band="10m", elements=12)
        m.set(band="40m")
        self.assertEqual(m["elements"], D.yagi_max("40m"))                        # no boom of a hundred metres
        old = {k: v for k, v in m.st["saved"][0].items() if k != "elements"}
        m.st["saved"] = [dict(old, kind="yagi", band="20m", f=14.175)]              # saved by 6.12: three elements
        m.open_design(0)
        self.assertEqual((m["kind"], m["elements"]), ("yagi", 3))
        m.stop()

    def test_building_sheet(self):
        from types import SimpleNamespace as NS
        from PySide6.QtCore import QObject, Signal
        from hud.antenna_model import Out
        from hud.antenna_page import AntennaPage

        class Core(QObject):
            qth_changed = Signal()
            cfg = NS(antenna_designer={}, qth_lat=52., qth_lon=5.)
        pg = AntennaPage(Core())
        pg.model.set(kind="vertical", band="40m")
        pg.model.out = Out(dict(pg.model.st))
        with tempfile.TemporaryDirectory() as d:
            f = pg.save_sheet(os.path.join(d, "a.pdf"))
            with open(f, "rb") as h:
                self.assertEqual(h.read(4), b"%PDF")
        pg.copy_list()
        self.assertIn("40m", self.app.clipboard().text())
        pg.model.stop()


if __name__ == "__main__":
    unittest.main()
