"""Console: VFO B, antenna port and the radio info that refreshes itself. Space: space weather now."""

import os
import sys
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class CatExtraTests(unittest.TestCase):
    def setUp(self):
        from modules.cat_interface import CatInterface
        p = mock.patch.object(CatInterface, "connected", new_callable=mock.PropertyMock, return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def _cat(self, rtype, answers=None):
        from modules.cat_interface import CatInterface
        c = CatInterface(NS(cat_radio_type=rtype))
        c._serial = mock.MagicMock()
        self.asked = []
        c._yaesu_raw = lambda cmd: (self.asked.append(cmd), (answers or {}).get(cmd))[1]
        return c

    def test_yaesu_vfo_b_split_and_antenna(self):
        c = self._cat("Yaesu (FT-950/2000/DX/3000/5000)", {"FB;": "07074000", "FT;": "1", "AN0;": "200"})
        self.assertEqual(c.read_extra(), {"vfo_b": 7_074_000, "split": True, "antenna": 2})
        c = self._cat("Yaesu (FT-950/2000/DX/3000/5000)", {"FB;": "07074000", "FT;": "0", "AN0;": "100"})
        self.assertEqual(c.read_extra(), {"vfo_b": 7_074_000, "split": False, "antenna": 1})

    def test_unknown_question_is_not_asked_forever(self):
        c = self._cat("Kenwood / Elecraft", {"FB;": "00007074000"})        # knows VFO B, not FT; no antenna
        for _ in range(6):
            self.assertEqual(c.read_extra(), {"vfo_b": 7_074_000, "split": None, "antenna": None})
        self.assertEqual(self.asked.count("FB;"), 6)
        self.assertEqual(self.asked.count("FT;"), c.EXTRA_TRIES)
        self.assertFalse(c.can_antenna())

    def _rigctld(self, targetable: bytes, freq=b"Freq: 7074000\n"):
        from modules.cat_interface import CatInterface
        c = CatInterface(NS(cat_radio_type="Hamlib rigctld (TCP)"))
        c._net = NS(kind="rigctld")
        self.asked = []

        def ext(line):
            self.asked.append(line)
            return {"\\dump_caps": b"dump_caps:\nTargetable features:" + targetable + b"\nCan get VFO:\tY\nRPRT 0\n",
                    "\\get_vfo_info VFOB": b"get_vfo_info: VFOB\n" + freq + b"Mode: USB\nSplit: 1\nRPRT 0\n"}.get(line, b"RPRT -11\n")
        c._rigctld_ext = ext
        return c

    def test_hamlib_reads_vfo_b_only_without_switching(self):
        c = self._rigctld(b" FREQ MODE")
        self.assertEqual(c.read_vfo_b(), (7_074_000, True))
        c.read_vfo_b()
        self.assertEqual(self.asked.count("\\dump_caps"), 1)               # asked once per connection
        c = self._rigctld(b" None")                                        # would switch the radio to VFO B
        self.assertIsNone(c.read_vfo_b())
        self.assertNotIn("\\get_vfo_info VFOB", self.asked)

    def test_controller_drops_late_answers_of_an_old_connection(self):
        _app()
        from hud.cat_controller import CatController
        from modules.config import AppConfig
        cat = CatController(AppConfig())
        got = []
        cat.extra_changed.connect(got.append)
        cat._on_extra(cat._gen - 1, {"vfo_b": 1})
        self.assertEqual((got, cat.extra), ([], {}))
        cat._on_extra(cat._gen, {"vfo_b": 2})
        self.assertEqual(cat.extra, {"vfo_b": 2})

    def test_core_follows_the_switch_on_the_radio(self):
        from hud.core import Core
        core = Core.__new__(Core)
        core.antenna = 1
        core.antenna_changed = mock.Mock()
        core.set_antenna = mock.Mock()
        Core._on_cat_extra(core, {"antenna": 2})
        self.assertEqual(core.antenna, 2)
        core.antenna_changed.emit.assert_called_once_with(2)
        Core._on_cat_extra(core, {"antenna": None})                        # not told: keep what we know
        self.assertEqual(core.antenna, 2)
        core.set_antenna.assert_not_called()                              # following never switches


class RigPanelTests(unittest.TestCase):
    def _panel(self):
        self.app = _app()
        from PySide6.QtCore import QObject, Signal
        from hud.cat_controller import CatController
        from hud.console_page import RigPanel
        from modules.config import AppConfig

        class Core(QObject):
            propagation_updated = Signal()
            antenna_changed = Signal(int)
            antenna = 0
            warn = ""
            sent: list = []

            def antenna_text(self, _hz):
                return self.warn

            def set_antenna(self, port):
                self.sent.append(port)
                self.antenna = port
                self.antenna_changed.emit(port)
                return True, ""
        core = Core()
        core.sent = []
        core.cfg = AppConfig()
        core.cfg.cat_radio_type = "Yaesu (FT-950/2000/DX/3000/5000)"
        core.cat = CatController(core.cfg)
        return core, RigPanel(core)

    def test_vfo_b_line(self):
        core, p = self._panel()
        self.assertTrue(p.vfo_b.isHidden())                                # no radio
        core.cat._on_poll(14_074_000)
        self.assertIn("—", p.vfo_b.text())
        core.cat._on_extra(core.cat._gen, {"vfo_b": 7_074_000, "split": True, "antenna": 1})
        self.assertFalse(p.vfo_b.isHidden())
        self.assertIn("7.074", p.vfo_b.text())
        self.assertIn("40m", p.vfo_b.text())
        self.assertIn("TX", p.vfo_b.text())

    def test_antenna_buttons_show_and_switch(self):
        core, p = self._panel()
        self.assertFalse(p.ant_btns[1].isEnabled())
        core.cat._on_poll(14_074_000)
        core.antenna = 1
        core.antenna_changed.emit(1)
        self.assertTrue(p.ant_btns[1].isChecked())
        with mock.patch("modules.config.save_config") as save:
            p.ant_btns[2].click()
        self.assertEqual(core.sent, [2])
        self.assertTrue(p.ant_btns[2].isChecked())
        self.assertFalse(p.ant_btns[1].isChecked())
        from modules import antenna_map as AM
        self.assertEqual(AM.for_freq(core.cfg, 14_074_000), 2)             # kept for this frequency
        save.assert_called_once()
        core.warn = "wrong port"
        core.antenna_changed.emit(2)
        self.assertEqual(p.ant_btns[2].toolTip(), "wrong port")


class RadioInfoAutoTests(unittest.TestCase):
    def _wait(self, cond):
        end = time.monotonic() + 3
        while not cond() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(cond())

    def test_reads_again_and_changes_in_place(self):
        self.app = _app()
        from hud.radio_info import RadioInfo
        res = [[("gain", [("agc", "slow"), ("att", "off")])], [("gain", [("agc", "fast")])],
               [("gain", [("agc", "fast"), ("att", "off"), ("preamp", "AMP 1")])]]
        n = []

        class Cat:
            connected = True

            def read_status(self):
                n.append(threading.current_thread().name)
                return res[min(len(n), 3) - 1]
        w = RadioInfo(Cat())
        w._auto.setInterval(20)
        w.show()
        self._wait(lambda: "gain" in w._cards)
        card = w._cards["gain"]
        self._wait(lambda: card.values["agc"].text() == "fast" if len(n) < 3 else True)
        self._wait(lambda: "preamp" in w._cards["gain"].values)            # a new value: cards built again
        self.assertIn("att", w._cards["gain"].values)
        w.hide()
        self._wait(lambda: not w._busy)
        k = len(n)
        end = time.monotonic() + 0.2
        while time.monotonic() < end:
            self.app.processEvents()
        self.assertEqual(len(n), k)                                       # hidden: the radio is left alone
        w.deleteLater()

    def test_one_missed_answer_keeps_its_place(self):
        self.app = _app()
        from hud import radio_info as RI
        w = RI.RadioInfo(None)
        w._show([("gain", [("agc", "slow"), ("att", "off")])], "")
        card = w._cards["gain"]
        for _ in range(RI.MISS_MAX - 1):
            w._show([("gain", [("agc", "fast")])], "")
            self.assertIs(w._cards["gain"], card)
        w._show([("gain", [("agc", "fast")])], "")
        self.assertNotIn("att", w._cards["gain"].values)
        w._auto.stop()


class SpaceNowTests(unittest.TestCase):
    def test_scales_table(self):
        from modules.charts import parse_scales
        day = lambda d, r, s, g, rp=None, sp=None: {"DateStamp": d, "R": {"Scale": r, "MinorProb": rp},   # noqa: E731
                                                   "S": {"Scale": s, "Prob": sp}, "G": {"Scale": g}}
        out = parse_scales({"0": day("2026-12-23", "1", "0", "2"), "-1": day("2026-12-22", "2", "0", "3"),
                            "1": day("2026-12-23", None, None, "1", "35", "5")})
        tab = out["noaa_table"]
        self.assertEqual((tab["0"]["R"], tab["0"]["G"], tab["-1"]["G"]), (1, 2, 3))
        self.assertEqual((tab["1"]["R"], tab["1"]["R_prob"], tab["1"]["S_prob"], tab["1"]["G"]), (None, 35, 5, 1))

    def test_values_at_the_qth(self):
        from hud.space_now import aurora_at, drap_at
        drap = {"lats": [89, 51, -89], "lons": [-178, 6, 178], "grid": [[0, 0, 0], [1, 7.5, 2], [0, 0, 0]]}
        self.assertEqual(drap_at(drap, 52, 5), 7.5)
        self.assertEqual(drap_at(drap, 52, -179.5), 1)
        self.assertIsNone(drap_at({}, 52, 5))
        g = bytearray(360 * 181)
        for lat, pct in ((65, 40), (60, 12), (52, 3)):
            g[(90 - lat) * 360 + 185] = round(pct * 2.55)
        self.assertEqual(aurora_at(bytes(g), 52, 5), (3, 60))
        self.assertEqual(aurora_at(bytes(g), -40, 5), (0, None))

    def test_headline(self):
        from hud.space_now import headline
        msg = "Space Weather Message Code: WATA20\r\nSerial Number: 1\r\n\r\nWATCH: Geomagnetic Storm Category G1 Predicted\r\n\r\nx"
        self.assertEqual(headline(msg), "WATCH: Geomagnetic Storm Category G1 Predicted")
        self.assertEqual(headline("nothing"), "")

    def test_messages_in_qth_time_with_zone(self):
        _app()
        from PySide6.QtCore import QObject, Signal
        from hud.space_now import SpaceNowPanel
        from modules import qtime as QT

        class DM(QObject):
            drap_ready, aurora_ready, xray_ready = Signal(object), Signal(object), Signal(list)
            kp_ready, bz_ready, alerts_ready = Signal(list), Signal(list), Signal(list)

        class Core(QObject):
            solar_updated, qth_changed = Signal(dict), Signal(float, float)
            solar: dict = {}
            cfg = NS(qth_lat=52.0, qth_lon=5.0)
        core = Core()
        core.data_mgr = DM()
        p = SpaceNowPanel(core)
        core.data_mgr.alerts_ready.emit([{"issued": "2026-12-22 05:38", "message": "\nWATCH: A <b> storm\n"},
                                         {"issued": "x", "message": "CANCEL WARNING: gone\n"}])
        import datetime as dt
        ts = dt.datetime(2026, 12, 22, 5, 38, tzinfo=dt.timezone.utc)
        self.assertIn(QT.zone_label(ts), p.msgs.text())
        self.assertIn("A &lt;b&gt; storm", p.msgs.text())
        self.assertNotIn("gone", p.msgs.text())
        core.data_mgr.xray_ready.emit([(5.0, 2e-6), (1.0, 3e-5)])
        self.assertTrue(p.facts["flare"].text().startswith("M3"))


class CountryLabelTests(unittest.TestCase):
    def test_every_country_has_a_label(self):
        from modules import mapview as M
        have = {e[0] for e in M._DXCC_CANONICAL}
        self.assertGreaterEqual(len(M._DXCC_CANONICAL), 340)                     # the DXCC list
        self.assertEqual(len({(e[0], e[1]) for e in M._DXCC_CANONICAL}), len(M._DXCC_CANONICAL))
        for p in "5N 9Q 5U TT 5T TL Z8 XT 3X E3 S0 5V J5 J2 9X 9U 3DA S9 3B8 FR S7 D6 YI 7O P5 XZ P2 GM ZA".split():
            self.assertIn(p, have)
        for p, _n, lat, lon in M._DXCC_CANONICAL:
            self.assertTrue(-90 <= lat <= 90 and -180 <= lon <= 180, p)

    def test_prefixes_in_the_hover_window(self):
        from modules import mapview as M
        self.assertEqual(M._country_prefixes("E7"), ["E7", "T9"])
        self.assertEqual(M._country_prefixes("FT"), ["FT"])                      # shared by several islands
        self.assertIn("5N", M._country_prefixes("5N"))

    def test_labels_never_overlap_and_more_appear_when_zoomed_in(self):
        _app()
        from PySide6.QtGui import QFont
        from modules.mapview import DXCCOverlayItem
        it = DXCCOverlayItem(declutter=True)
        f = QFont("Segoe UI", 9)
        far, near = it._fitting(4.0, f, f), it._fitting(1.0, f, f)
        self.assertGreater(len(far), 20)
        self.assertGreater(len(near), len(far))
        self.assertGreater(sum(v == 2 for v in near.values()), sum(v == 2 for v in far.values()))


if __name__ == "__main__":
    unittest.main()
