"""FT-950 window: every key and knob gives the right CAT command, and the panel shows what the radio says."""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from modules import ft950 as F


class FakeFt950:
    """A serial port with an FT-950 behind it: keeps its settings and answers read commands."""

    def __init__(self):
        self.is_open, self.power, self.model = True, True, "0310"
        self.out, self.log = b"", []
        self.fa, self.fb, self.mode, self.off, self.rt, self.xt, self.ch, self.vm = \
            14195000, 7074000, "2", 0, "0", "0", 1, "0"
        self.v = {"AN0": "1", "RA0": "0", "PA0": "1", "RF0": "0", "GT0": "4", "NB0": "0", "NA0": "0", "NR0": "0",
                  "BC0": "0", "AC": "000", "VX": "0", "MX": "0", "ML0": "000", "ML1": "100", "PR": "0", "CS": "0",
                  "BI": "0", "KR": "0", "TS": "0", "FS": "0", "LK": "0", "MS": "1", "MG": "128", "KS": "020",
                  "SQ0": "000", "AG0": "060", "RG0": "255", "IS0": "+0000", "SH0": "00", "CO00": "0000",
                  "CO01": "1500", "BP00": "000", "BP01": "100", "FR": "0", "FT": "0", "EX027": "0", "EX050": "+05"}
        self.refuse = set()

    # pyserial
    @property
    def in_waiting(self):
        return len(self.out)

    def read(self, n):
        r, self.out = self.out[:n], self.out[n:]
        return r

    def reset_input_buffer(self):
        self.out = b""

    def flush(self):
        pass

    def close(self):
        self.is_open = False

    def write(self, data):
        for c in data.decode().split(";")[:-1]:
            self.log.append(c)
            if self.power or c == "PS1":
                self._one(c)

    def _say(self, s):
        self.out += (s + ";").encode()

    def _one(self, c):
        if c in self.refuse:
            return self._say("?")
        if c == "ID":
            return self._say("ID" + self.model)
        if c == "IF":
            return self._say(f"IF{self.ch:03d}{self.fa:08d}{self.off:+05d}{self.rt}{self.xt}{self.mode}{self.vm}0000")
        fixed = {"FA": f"FA{self.fa:08d}", "FB": f"FB{self.fb:08d}", "SM0": "SM0128", "MD0": "MD0" + self.mode,
                 "TX": "TX" + ("1" if self.v["MX"] == "1" else "0")}
        if c in fixed:
            return self._say(fixed[c])
        if c in self.v:
            return self._say(c + self.v[c])
        if c[:2] == "RM" and len(c) == 3:
            return self._say(c + "090")
        k, a = c[:2], c[2:]
        if k == "FA":
            self.fa = int(a)
        elif k == "FB":
            self.fb = int(a)
        elif k == "MD":
            self.mode = a[1:]
        elif k == "RT":
            self.rt = a
        elif k == "XT":
            self.xt = a
        elif k == "RC":
            self.off = 0
        elif k == "RU":
            self.off += int(a)
        elif k == "RD":
            self.off -= int(a)
        elif k == "MC":
            self.ch = int(a)
        elif k == "BS":
            self.fa = [1840000, 3700000, 0, 7100000, 10120000, 14200000, 18130000, 21300000, 24950000, 28500000,
                       50150000, 1000000][int(a)]
        elif k == "AB":
            self.fb = self.fa
        elif k == "SV":
            self.fa, self.fb = self.fb, self.fa
        elif k == "VM":
            self.vm = "1" if self.vm == "0" else "0"
        elif k == "FT":
            self.v["FT"] = str(int(a) % 2)
        elif k == "PS":
            self.power = a == "1"
        elif k in ("MA", "AM", "QI", "QR"):
            pass
        else:
            for p in sorted(self.v, key=len, reverse=True):
                if c.startswith(p) and len(c) == len(p) + len(self.v[p]):
                    self.v[p] = c[len(p):]
                    return
            self._say("?")


class ControlTests(unittest.TestCase):
    """What each key and knob sends (no radio, no thread)."""

    def setUp(self):
        self.sent, self.said = [], []
        self.c = F.Ft950Control(lambda cmd: self.sent.append(cmd), lambda key, **kw: self.said.append(key))
        self.c.st.update(on=True, freq=14195000, freq_b=7074000, mode="USB")

    def _press(self, name):
        self.sent.clear()
        self.c.press(name)
        return [x for cmd in self.sent for x in cmd.cmds]

    def test_plain_keys(self):
        for name, want in {"MONI": "ML0001;", "PROC": "PR2;", "SPOT": "CS1;", "BK-IN": "BI1;", "KEYER": "KR1;",
                           "AGC": "GT01;", "METER": "MS3;", "ANT 1-2": "AN02;", "TUNE": "AC001;", "ATT": "RA01;",
                           "IPO": "PA01;", "R.FLT": "RF03;", "NB": "NB01;", "NAR": "NA01;", "SPLIT": "FT3;",
                           "FAST": "FS1;", "LOCK": "LK1;", "STO": "QI;", "RCL": "QR;", "A>B": "AB;", "A<>B": "SV;",
                           "V/M": "VM;", "M>A": "MA;", "RX CLAR": "RT1;", "TX CLAR": "XT1;", "CLAR CLEAR": "RC;",
                           "A RX": "FR0;", "B RX": "FR4;", "A TX": "FT2;", "B TX": "FT3;", "SSB": "MD01;",
                           "CW": "MD03;", "AM/FM": "MD05;", "RTTY/PKT": "MD06;", "GRP": "MC001;"}.items():
            self.assertEqual(self._press(name), [want], name)

    def test_band_keys(self):
        codes = [self._press(b)[0] for b in F.BANDS if b != "ENT"]
        self.assertEqual(codes, ["BS00;", "BS01;", "BS03;", "BS04;", "BS05;", "BS06;", "BS07;", "BS08;", "BS09;",
                                 "BS11;", "BS10;"])

    def test_every_key_does_something(self):
        from hud.ft950_draw import KEYS
        self.c.allow_tx = True
        for q in KEYS:
            self.sent.clear(), self.said.clear()
            before = (self.c.sel, self.c.sub, self.c.entry)
            self.c.press(q.name)
            if q.name in F.MOMENTARY:
                self.c.momentary(q.name, True)
            self.assertTrue(self.sent or self.said or before != (self.c.sel, self.c.sub, self.c.entry) or q.name == "SHIFT",
                            q.name)
            self.c.entry = None

    def test_nothing_transmits_without_permission(self):
        for name in ("MOX", "VOX"):
            self.assertEqual(self._press(name), [], name)
        self.c.hold("TUNE")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.said, ["tx_locked"] * 3)
        self.c.allow_tx = True
        self.assertEqual(self._press("MOX"), ["MX1;"])
        self.assertTrue(self.c.mox_by_us)
        self.c.allow_tx = False
        self.assertEqual(self._press("MOX"), ["MX0;"])           # stopping always works

    def test_store_and_power_off_need_holding(self):
        self.assertEqual(self._press("A>M"), [])
        self.assertEqual(self._press("POWER"), [])
        self.sent.clear()
        self.c.hold("A>M")
        self.c.hold("POWER")
        self.assertEqual([x for m in self.sent for x in m.cmds], ["AM;", "PS0;"])

    def test_dial(self):
        self.c.turn("DIAL", 3.7)
        self.assertEqual(self.sent[-1].cmds, ["FA14195020;"])
        self.c.st["fast"] = True
        self.c.turn("DIAL", -2)
        self.assertEqual(self.sent[-1].cmds, ["FA14194900;"])
        n = len(self.sent)
        self.c.st["lock"] = True
        self.assertFalse(self.c.turn("DIAL", 90))
        self.assertEqual(len(self.sent), n)

    def test_levels_stay_in_range(self):
        for knob, lo, hi in (("AF GAIN", "AG0000;", "AG0255;"), ("RF GAIN", "RG0000;", "RG0255;"),
                             ("SQL", "SQ0000;", "SQ0255;"), ("MIC GAIN", "MG000;", "MG255;"),
                             ("SPEED", "KS004;", "KS060;"), ("MONI LEVEL", "ML1001;", "ML1255;")):
            self.c.set_level(knob, 30)
            self.c.turn(knob, -400)
            self.assertEqual(self.sent[-1].cmds, [lo], knob)
            self.c.turn(knob, 400)
            self.assertEqual(self.sent[-1].cmds, [hi], knob)

    def test_select_knob(self):
        self.c.turn("SELECT", 18)
        self.assertEqual(self.sent[-1].cmds, ["IS0+0040;"])
        self.c.press("WIDTH")
        self.c.turn("SELECT", 9)
        self.assertEqual(self.sent[-1].cmds, ["SH001;"])
        self.assertEqual(self._press("NOTCH"), ["BP00001;"])
        self.c.turn("SELECT", 9)
        self.assertEqual(self.sent[-1].cmds, ["BP01101;"])
        self.assertEqual(self._press("NOTCH"), ["BP00000;"])     # again: off
        self.assertEqual(self._press("CONT"), ["CO000001;"])
        self.c.turn("SELECT", -9)
        self.assertEqual(self.sent[-1].cmds, ["CO011400;"])
        self.assertEqual(self._press("CLEAR"), ["IS0+0000;", "SH000;", "CO000000;", "BP00000;"])

    def test_contour_in_the_figures_of_the_radio(self):
        self.c.apply(F.parse("CO00;", "00"))
        self.c.apply(F.parse("CO01;", "15"))
        self.assertEqual(self.c.st["cont_f"], 1500)
        self.assertEqual(self._press("CONT"), ["CO0001;"])
        self.c.turn("SELECT", 9)
        self.assertEqual(self.sent[-1].cmds, ["CO0116;"])
        self.c.apply(F.parse("CO00;", "001"))                  # three figures, still steps of 100 Hz
        self.c.apply(F.parse("CO01;", "020"), self.sent[-1])
        self.assertEqual(self.c.st["cont_f"], 2000)
        self.c.turn("SELECT", 9)
        self.assertEqual(self.sent[-1].cmds, ["CO01021;"])

    def test_sub_knob(self):
        self.c.turn("SUB", 9)
        self.assertEqual(self.sent[-1].cmds, ["FB07074010;"])
        self.c.press("MHz")
        self.c.turn("SUB", 9)
        self.assertEqual(self.sent[-1].cmds, ["FB08074010;"])
        self.c.press("MHz")
        self.c.st["rx_clar"] = True
        self.c.turn("SUB", -18)
        self.assertEqual(self.sent[-1].cmds, ["RC;", "RD0020;"])
        self.c.press("MCH")
        self.c.turn("SUB", 9)
        self.assertEqual(self.sent[-1].cmds, ["MC001;"])

    def test_typed_frequency(self):
        for b in ("ENT", "7", "50", "21", "10"):                 # 3 0 7 4
            self.c.press(b)
        self.assertEqual(self.c.entry, "3074")
        self.assertEqual(self._press("ENT"), ["FA03074000;"])
        self.assertEqual(F.entry_hz("14.195"), 14195000)
        self.assertEqual(F.entry_hz("7074"), 7074000)
        self.assertIsNone(F.entry_hz("99000"))
        self.assertIsNone(F.entry_hz("1.2.3"))

    def test_old_polls_do_not_undo_a_new_setting(self):
        self.c.set_level("AF GAIN", 90)
        cmd = self.sent[-1]
        self.c.apply({"af": 60, "rf": 10})                       # polled before the radio had the command
        self.assertEqual((self.c.st["af"], self.c.st["rf"]), (90, 10))
        self.c.apply({"af": 88}, cmd)                            # read back: the radio decides
        self.assertEqual(self.c.st["af"], 88)
        self.assertEqual(self.said, ["refused"])

    def test_panel_goes_on_after_the_first_full_reading(self):
        radio, events = FakeFt950(), []

        def query(cmd):
            radio.reset_input_buffer()
            radio.write(cmd.encode())
            return radio.read(99).decode().rstrip(";")[len(cmd) - 1:]
        s = F.Ft950Session(query, lambda c: True, lambda kind, data: events.append((kind, data)))
        s.start()
        end = time.monotonic() + 5
        while time.monotonic() < end and ("online", True) not in events:
            time.sleep(0.01)
        s.stop()
        first = next(data for kind, data in events[:events.index(("online", True))] if kind == "values")
        self.assertEqual((first["freq"], first["af"]), (14195000, 60))

    def test_answers_that_make_no_sense(self):
        for cmd in F.READS:
            for a in (None, "", "?", "xyz"):
                self.assertEqual(F.parse(cmd, a), {}, (cmd, a))


class WindowTests(unittest.TestCase):
    """The whole chain: mouse → CAT connection → radio → panel."""

    def setUp(self):
        from PySide6.QtWidgets import QApplication
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        from hud.ft950_window import Ft950Window
        self.app = QApplication.instance() or QApplication([])
        cfg = AppConfig()
        cfg.cat_enabled, cfg.cat_radio_type = True, "Yaesu (FT-950/2000/DX/3000/5000)"
        self.cat = CatController(cfg)
        self.radio = FakeFt950()
        self.cat._cat._serial = self.radio
        self.cat._set_state("online")
        self.w = Ft950Window(cfg, self.cat)
        self.w.resize(1300, 520)
        self.w.open()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()

    def _until(self, fn, s=6.0):
        end = time.monotonic() + s
        while time.monotonic() < end:
            self.app.processEvents()
            if fn():
                return True
            time.sleep(0.005)
        return False

    def _click(self, name):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.mouseClick(self.w.panel, Qt.MouseButton.LeftButton, pos=self.w.panel.centre(name).toPoint())

    def test_panel_reads_the_radio(self):
        st = self.w.control.st
        self.assertTrue(self._until(lambda: st["on"] and st["freq"] == 14195000 and st["af"] == 60))
        self.assertEqual((st["mode"], st["freq_b"], st["ipo"], st["mic"]), ("USB", 7074000, 1, 128))
        self.radio.fa, self.radio.v["RA0"] = 14200000, "2"       # turned on the radio itself
        self.assertTrue(self._until(lambda: st["freq"] == 14200000 and st["att"] == 2))
        self.assertEqual(self.cat.freq, 14200000)                 # the rest of HAMIOS follows

    def test_mouse_works_the_radio(self):
        st = self.w.control.st
        self._until(lambda: st["on"] and st["af"] == 60)
        self._click("NB")
        self._click("7")
        self._click("LOCK")
        self.assertTrue(self._until(lambda: self.radio.v["NB0"] == "1" and self.radio.fa == 7100000
                                    and self.radio.v["LK"] == "1" and st["freq"] == 7100000))
        self.assertTrue(st["nb"] and st["lock"])

    def test_every_lamp_follows_its_function(self):
        from hud.ft950_draw import KEYS
        panel, st = self.w.panel, self.w.control.st
        self._until(lambda: st["on"] and st["af"] == 60)
        for name, off, on in (("MONI", {"moni": False}, {"moni": True}), ("PROC", {"proc": 0}, {"proc": 1}),
                              ("SPOT", {"spot": False}, {"spot": True}), ("BK-IN", {"bkin": False}, {"bkin": True}),
                              ("KEYER", {"keyer": False}, {"keyer": True}), ("AGC", {"agc": 4}, {"agc": 2}),
                              ("CONT", {"cont": False}, {"cont": True}), ("NOTCH", {"notch": False}, {"notch": True}),
                              ("ATT", {"att": 0}, {"att": 1}), ("IPO", {"ipo": 1}, {"ipo": 0}),
                              ("R.FLT", {"rflt": 4}, {"rflt": 3}), ("NB", {"nb": 0}, {"nb": 1}),
                              ("RX CLAR", {"rx_clar": False}, {"rx_clar": True}), ("VOX", {"vox": False}, {"vox": True}),
                              ("TX CLAR", {"tx_clar": False}, {"tx_clar": True})):
            st.update(off)
            self.assertNotIn(name, panel.lamps())
            st.update(on)
            self.assertIn(name, panel.lamps())
            self.assertIn(name, panel._look())                    # so a change repaints the key
        self.assertEqual({k.name for k in KEYS if k.kind == "slot" and not k.lamp},
                         {"METER", "CLEAR", "CLAR CLEAR"})        # these only do something once

    def test_fast_turning_sends_the_last_value(self):
        st = self.w.control.st
        self._until(lambda: st["on"] and st["af"] == 60)
        for _ in range(300):
            self.w.panel.turn("DIAL", 1.8)
        self.assertTrue(self._until(lambda: self.radio.fa == 14198000))
        self.assertLess(sum(c.startswith("FA1") for c in self.radio.log), 60)
        self.assertTrue(self._until(lambda: st["freq"] == 14198000))

    def test_transmit_ends_when_the_window_closes(self):
        self._until(lambda: self.w.control.st["on"])
        self._click("MOX")
        self.assertFalse(self._until(lambda: self.radio.v["MX"] == "1", .5))
        self.w.tx_box.setChecked(True)
        self._click("MOX")
        self.assertTrue(self._until(lambda: self.radio.v["MX"] == "1" and self.w.control.st["tx"]))
        self.w.close()
        self.assertEqual(self.radio.v["MX"], "0")

    def test_transmit_ends_when_cat_stops(self):
        self._until(lambda: self.w.control.st["on"])
        self.w.tx_box.setChecked(True)
        self._click("MOX")
        self.assertTrue(self._until(lambda: self.radio.v["MX"] == "1"))
        self.cat.stop(wait=True)
        self.assertEqual(self.radio.v["MX"], "0")

    def test_power(self):
        st = self.w.control.st
        self._until(lambda: st["on"])
        self.w._key("hold", "POWER")
        self.assertTrue(self._until(lambda: not self.radio.power and not st["on"], 8))
        self._click("POWER")
        self.assertTrue(self._until(lambda: st["on"], 8))
        self.assertGreaterEqual(self.radio.log.count("PS1"), 2)

    def test_refused_setting_goes_back(self):
        st = self.w.control.st
        self._until(lambda: st["on"] and st["af"] == 60)
        self.radio.refuse.add("RA01")
        self._click("ATT")
        self.assertTrue(self._until(lambda: "RA01" in self.radio.log and st["att"] == 0))

    def test_other_radio_gets_no_commands(self):
        self.w.close()
        self.radio.model = "0570"
        self.radio.log.clear()
        self.w.open()
        self._until(lambda: self.w._model == "0570")
        self.assertFalse(self.w.control.st["on"])
        self._click("NB")
        self._until(lambda: False, .3)
        self.assertEqual({c for c in self.radio.log if c != "ID"}, set())

    def test_glass_background(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QImage, QRegion
        from hud.ft950_window import GLASS
        self.assertTrue(self.w.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
        img = QImage(self.w.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        self.w.render(img, QPoint(), QRegion(), self.w.RenderFlag.DrawChildren)
        w, h = self.w.width(), self.w.height()
        self.assertEqual(img.pixelColor(w // 2, 4).alpha(), GLASS.alpha())           # dark glass
        self.assertEqual(img.pixelColor(0, 0).alpha(), 0)                            # round corner
        self.assertEqual(img.pixelColor(self.w.panel.centre("DIAL").toPoint()
                                        + self.w.panel.pos()).alpha(), 255)         # the radio itself is solid
        E = Qt.Edge
        self.assertEqual(self.w.edges(QPointF(2, 2)), E.LeftEdge | E.TopEdge)
        self.assertEqual(self.w.edges(QPointF(w - 2, h / 2)), E.RightEdge)
        self.assertFalse(self.w.edges(QPointF(w / 2, h / 2)))
        from PySide6.QtTest import QTest
        g, L = self.w.geometry(), Qt.MouseButton.LeftButton
        for dx, dy, size in ((-60, -40, (w - 60, h - 40)), (-5000, -5000, None)):
            corner = QPoint(self.w.width() - 2, self.w.height() - 2)
            QTest.mousePress(self.w, L, pos=corner)
            if self.w._resize is None:                       # the system does it here
                break
            QTest.mouseMove(self.w, corner + QPoint(dx, dy))
            QTest.mouseRelease(self.w, L, pos=corner)
            self.assertEqual(self.w.geometry().topLeft(), g.topLeft())
            if size:
                self.assertEqual((self.w.width(), self.w.height()), size)
            else:                                            # never smaller than the smallest panel
                self.assertGreaterEqual(self.w.panel.width(), self.w.panel.minimumWidth())
        self.w.close_btn.click()
        self.assertFalse(self.w.isVisible())

    def test_menu_item(self):
        from hud.ft950_window import MenuDialog
        self._until(lambda: self.w.control.st["on"])
        d = MenuDialog(self.w, 50)
        self.assertTrue(self._until(lambda: d.value.text() == "+05"))
        d.value.setText("7")                                     # sign missing: not sent
        d.write()
        self.assertEqual(self.radio.v["EX050"], "+05")
        d.value.setText("-7")
        d.write()
        self.assertTrue(self._until(lambda: self.radio.v["EX050"] == "-07" and d.value.text() == "-07"))
        d.nr.setValue(99)                                        # unknown number: nothing to change
        d.read()
        self._until(lambda: False, 1.0)
        self.assertFalse(d.write_btn.isEnabled())
        d.deleteLater()

    def test_paints_at_every_size(self):
        self._until(lambda: self.w.control.st["on"])
        for w, h in ((720, 300), (1300, 520), (2200, 900)):
            self.w.resize(w, h)
            self.assertFalse(self.w.grab().isNull())


if __name__ == "__main__":
    unittest.main()
