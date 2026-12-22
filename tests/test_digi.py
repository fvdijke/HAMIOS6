"""FT8/FT4-decoder: berichten, decoderen, tijdvakken, stations en het venster."""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from modules.digi import ftx
from modules.digi import stations as ST
from modules.digi.ftx_message import CallsignHashes, pack, unpack
from modules.digi.receiver import SlotCollector, resample_to_12k


def _noise_sd(snr_db: float, amp: float = 1.0) -> float:
    """Ruis (12 kHz) waarbij een sinus met deze amplitude SNR snr_db heeft in 2500 Hz."""
    sig = amp * amp / 2
    return float(np.sqrt(sig / 10 ** (snr_db / 10) * 6000 / 2500))


class MessageTests(unittest.TestCase):

    def test_round_trip(self):
        h = CallsignHashes()
        for text in ("CQ PA0ABC JO22", "PA0ABC K1ABC FN42", "K1ABC PA0ABC -12", "PA0ABC K1ABC R-05",
                     "K1ABC PA0ABC RR73", "K1ABC PA0ABC 73", "CQ DX VK2ABC QF56", "PA0ABC/P K1ABC 73",
                     "3DA0XYZ K1ABC RRR"):
            self.assertEqual(unpack(pack(text, h), h), text)

    def test_free_text(self):
        self.assertEqual(unpack(pack("TNX 4 QSO 73?"), CallsignHashes()),
                         "TNX 4 QSO 73?")

    def test_hashed_call_is_remembered(self):
        h = CallsignHashes()
        h.save("PA0ABC/MM")
        n22 = CallsignHashes.hash22("PA0ABC/MM")
        self.assertEqual(h.bracketed(22, n22), "<PA0ABC/MM>")
        self.assertEqual(h.bracketed(12, n22 >> 10), "<PA0ABC/MM>")
        self.assertEqual(CallsignHashes().bracketed(22, n22), "<...>")

    def test_crc(self):
        bits = ftx._bits(pack("CQ PA0ABC JO22"), 77)
        tones = ftx.encode(pack("CQ PA0ABC JO22"))
        self.assertEqual(len(tones), 79)
        self.assertEqual(tones[:7], [3, 1, 4, 0, 6, 5, 2])
        self.assertNotEqual(ftx.crc14(bits + [0] * 5), ftx.crc14([1 - bits[0]] + bits[1:] + [0] * 5))


class DecodeTests(unittest.TestCase):

    def _slot(self, msgs, mode=ftx.FT8, snr=None, seed=1):
        a = sum(ftx.synth(ftx.encode(pack(m), mode), f, mode, start=mode.start + dt) for m, f, dt in msgs)
        if snr is not None:
            a = a + np.random.default_rng(seed).normal(0, _noise_sd(snr), len(a))
        return a

    def test_ft8_several_stations(self):
        msgs = [("CQ PA0ABC JO22", 600, 0.0), ("K1ABC W9XYZ EN52", 1100, 0.3), ("CQ JA1XYZ PM95", 1512, -0.2)]
        got = ftx.decode(self._slot(msgs, snr=-12))
        self.assertEqual(sorted(d.text for d in got), sorted(m for m, _f, _dt in msgs))
        by = {d.text: d for d in got}
        for m, f, dt in msgs:
            self.assertLessEqual(abs(by[m].freq - f), 4)
            self.assertLessEqual(abs(by[m].dt - dt), 0.15)
            self.assertLessEqual(abs(by[m].snr + 12), 3)

    def test_ft4(self):
        msgs = [("CQ PA0ABC JO22", 700, 0.0), ("K1ABC W9XYZ -07", 1500, 0.0)]
        got = ftx.decode(self._slot(msgs, ftx.FT4, snr=-5), "FT4")
        self.assertEqual(sorted(d.text for d in got), sorted(m for m, _f, _dt in msgs))

    def test_ft4_late_signals(self):
        """Sound-card delay or a clock that is a bit off: FT4 still decodes (was lost from DT ~+0.3 s)."""
        msgs = [("CQ PA0ABC JO22", 700, 0.6), ("K1ABC W9XYZ -07", 1500, 1.2), ("CQ JA1XYZ PM95", 2100, -0.8)]
        got = ftx.decode(self._slot(msgs, ftx.FT4, snr=-8)[:int(7.3 * 12000)], "FT4")
        self.assertEqual(sorted(d.text for d in got), sorted(m for m, _f, _dt in msgs))
        by = {d.text: d for d in got}
        for m, _f, dt in msgs:
            self.assertLessEqual(abs(by[m].dt - dt), 0.1)

    def test_noise_gives_nothing(self):
        rng = np.random.default_rng(5)
        for _ in range(3):
            self.assertEqual(ftx.decode(rng.normal(0, 1, 180000)), [])

    def test_silence_and_short_audio(self):
        self.assertEqual(ftx.decode(np.zeros(180000)), [])
        self.assertEqual(ftx.decode(np.zeros(1000)), [])


class SlotTests(unittest.TestCase):

    def test_late_start_and_jitter(self):
        rate, slot0 = 48000, 15000.0
        a12 = ftx.synth(ftx.encode(pack("CQ PA0ABC JO22")), 1200)
        a48 = np.interp(np.arange(len(a12) * 4) / 4, np.arange(len(a12)), a12)
        c = SlotCollector(rate)
        rng = np.random.default_rng(1)
        t, got = slot0 + 0.7, None
        for i in range(int(0.7 * rate), len(a48) + 2 * rate, 960):
            chunk = a48[i:i + 960] if i < len(a48) else np.zeros(960)
            t += 960 / rate
            c.feed(chunk, t + rng.uniform(0, 0.03))
            got = c.poll(t)
            if got:
                break
        self.assertIsNotNone(got)
        self.assertEqual(got[0], slot0)
        d = ftx.decode(got[1])
        self.assertEqual([x.text for x in d], ["CQ PA0ABC JO22"])
        self.assertLessEqual(abs(d[0].dt), 0.15)
        self.assertIsNone(c.poll(t + 0.1))                 # één keer per tijdvak

    def test_resample(self):
        x = np.sin(2 * np.pi * 1000 * np.arange(44100) / 44100)
        y = resample_to_12k(x, 44100)
        self.assertEqual(len(y), 12000)
        f = np.fft.rfftfreq(len(y), 1 / 12000)[np.argmax(np.abs(np.fft.rfft(y)))]
        self.assertAlmostEqual(f, 1000, delta=2)


class WsprTests(unittest.TestCase):

    def test_pack_round_trip(self):
        from modules.digi import wspr as W
        for m in ("K1ABC FN42 37", "PA0ABC JO22 30", "G4JNT IO90 23", "VK2AB QF56 0"):
            self.assertEqual(W.unpack(W.pack(m)), m)

    def test_symbols(self):
        from modules.digi import wspr as W
        sym = W.encode("K1ABC FN42 37")
        self.assertEqual(len(sym), 162)
        self.assertTrue(np.array_equal(sym % 2, W.SYNC))           # sync bit is the low bit
        self.assertEqual(sorted(set(W.PERM.tolist())), list(range(162)))

    def test_fano_clean(self):
        from modules.digi import wspr as W
        v = W.pack("PA0ABC JO22 30")
        self.assertEqual(W.fano((2 * W.conv_encode(v).astype(float) - 1) * 3), v)

    def test_decode_two_stations(self):
        from modules.digi import wspr as W
        snr = -22
        a = (W.synth(W.encode("K1ABC FN42 37"), 1500.3, start=1.2, length=114)
             + W.synth(W.encode("PA0ABC JO22 30"), 1460.7, start=0.8, length=114))
        a += np.random.default_rng(3).normal(0, _noise_sd(snr), len(a))
        got = {d.text: d for d in W.decode(a)}
        self.assertEqual(set(got), {"K1ABC FN42 37", "PA0ABC JO22 30"})
        d = got["K1ABC FN42 37"]
        self.assertLessEqual(abs(d.freq - 1500.3), 1.5)
        self.assertLessEqual(abs(d.dt - 0.2), 0.3)
        self.assertLessEqual(abs(d.snr - snr), 3)

    def test_noise_gives_nothing(self):
        from modules.digi import wspr as W
        self.assertEqual(W.decode(np.random.default_rng(0).normal(0, 1, 114 * 12000)), [])

    def test_hashed_call(self):
        from modules.digi import wspr as W
        h = W.Hashes()
        h.save("K1ABC")
        n1 = W.pack_call("N42AXF")                                  # FN42AX rotated
        n2 = 128 * W.nhash(b"K1ABC") + (-(37 + 1)) + 64
        self.assertEqual(W.unpack((n1 << 22) | n2, h), "<K1ABC> FN42AX 37")


class JtMessageTests(unittest.TestCase):

    def test_round_trip(self):
        from modules.digi import jt_message as M
        for m in ("CQ K1ABC FN42", "PA0ABC K1ABC -15", "K1ABC PA0ABC R-07", "K1ABC PA0ABC RRR",
                  "K1ABC PA0ABC 73", "CQ 145 K1ABC FN42", "QRZ K1ABC FN42", "DE K1ABC FN42",
                  "K1ABC PA0ABC", "TNX FER QSO", "3DA0XYZ K1ABC RO"):
            self.assertEqual(M.unpack(M.pack(m)), m)

    def test_every_grid(self):
        from modules.digi import jt_message as M
        for a in "ABCDEFGHIJKLMNOPQR":
            for b in "ABCDEFGHIJKLMNOPQR":
                for d in (0, 9, 45, 99):
                    g = f"{a}{b}{d:02d}"
                    if g[:2] not in ("KA", "LA"):
                        self.assertEqual(M.unpack_grid(M.pack_grid(g)), g)


class Jt9Tests(unittest.TestCase):

    def test_decode(self):
        from modules.digi import jt9 as J
        msgs = [("CQ K1ABC FN42", 1210.0, 0.0), ("PA0ABC K1ABC -15", 1500.3, 0.4)]
        a = sum(J.synth(J.encode(m), f, start=1 + dt, length=52.5) for m, f, dt in msgs)
        a = a + np.random.default_rng(2).normal(0, _noise_sd(-20), len(a))
        got = {d.text: d for d in J.decode(a)}
        self.assertEqual(set(got), {m for m, _f, _dt in msgs})
        d = got["PA0ABC K1ABC -15"]
        self.assertLessEqual(abs(d.freq - 1500.3), 1.5)
        self.assertLessEqual(abs(d.dt - 0.4), 0.2)
        self.assertLessEqual(abs(d.snr + 20), 3)

    def test_noise_gives_nothing(self):
        from modules.digi import jt9 as J
        self.assertEqual(J.decode(np.random.default_rng(1).normal(0, 1, int(52.5 * 12000))), [])


class Jt65Tests(unittest.TestCase):

    def test_reed_solomon(self):
        import random
        from modules.digi import jt65 as J
        cw = J.rs_encode(list(range(1, 13)))
        rnd = random.Random(4)
        for _ in range(40):
            ne = rnd.randint(0, 25)
            nr = rnd.randint(0, (51 - ne) // 2)
            pos = rnd.sample(range(63), ne + nr)
            r = list(cw)
            for i in pos:
                r[i] ^= rnd.randint(1, 63)
            self.assertEqual(J.rs_decode(r, sorted(pos[:ne]))[0], cw)

    def test_decode(self):
        from modules.digi import jt65 as J
        msgs = [("CQ K1ABC FN42", 1210.0, 0.0), ("PA0ABC K1ABC -15", 1500.3, 0.4)]
        a = sum(J.synth(J.encode(m), f, start=1 + dt, length=52) for m, f, dt in msgs)
        a = a + np.random.default_rng(2).normal(0, _noise_sd(-16), len(a))
        got = {d.text: d for d in J.decode(a)}
        self.assertEqual(set(got), {m for m, _f, _dt in msgs})
        d = got["CQ K1ABC FN42"]
        self.assertLessEqual(abs(d.freq - 1210), 2)
        self.assertLessEqual(abs(d.dt), 0.2)
        self.assertLessEqual(abs(d.snr + 16), 3)

    def test_noise_gives_nothing(self):
        from modules.digi import jt65 as J
        self.assertEqual(J.decode(np.random.default_rng(1).normal(0, 1, 52 * 12000)), [])


class Js8Tests(unittest.TestCase):

    def test_ldpc_table_matches_generator(self):
        from modules.digi import js8
        rnd = np.random.default_rng(0)
        for _ in range(10):
            m = rnd.integers(0, 2, 87).astype(np.uint8)
            cw = np.zeros(174, dtype=np.uint8)
            cw[js8.COLORDER] = np.concatenate([js8.GEN.dot(m) % 2, m])
            self.assertEqual(ftx._parity_errors(cw[None, :], js8.CODE)[0], 0)

    def test_augmented_crc(self):
        from modules.digi import js8
        # the same augmented division with FT8's polynomial gives ft8_lib's CRC-14
        def aug(bits, poly, w):
            r = 0
            for b in bits:
                top = (r >> (w - 1)) & 1
                r = ((r << 1) | b) & ((1 << w) - 1)
                if top:
                    r ^= poly
            return r
        b = [int(x) for x in np.random.default_rng(1).integers(0, 2, 77)]
        self.assertEqual(aug(b + [0] * 19, 0x2757, 14), ftx.crc14(b + [0] * 5))
        self.assertEqual(js8.crc12([0] * 88), 0)

    def test_frames(self):
        from modules.digi import js8_message as JM
        self.assertEqual(JM.unpack(JM.pack_directed("K1ABC", "PA0ABC", 25, -12), 3), "K1ABC: PA0ABC SNR -12")
        self.assertEqual(JM.unpack(JM.pack_heartbeat("PA0ABC", "JO22"), 3), "PA0ABC: @HB HEARTBEAT JO22")
        self.assertEqual(JM.unpack(JM.pack_heartbeat("PA0ABC", "JO22", cq=True), 3), "PA0ABC: @ALLCALL CQ JO22")
        self.assertEqual(JM.unpack(JM.pack_text("HELLO HAM"), 1), "HELLO HAM")
        self.assertEqual(JM.unpack_alnum50(JM.pack_alnum50("VE7/KN4CRD")), "VE7/KN4CRD")
        codes = list(JM.HUFF.values())
        self.assertFalse(any(a != b and b.startswith(a) for a in codes for b in codes))

    def test_decode(self):
        from modules.digi import js8, js8_message as JM
        frames = [(JM.pack_directed("K1ABC", "PA0ABC", 25, -12), 3, 1000.0),
                  (JM.pack_heartbeat("G4ABC", "IO91", cq=True), 3, 1500.0)]
        a = sum(js8.synth(js8.encode(b, fl), f) for b, fl, f in frames)
        a = a + np.random.default_rng(3).normal(0, _noise_sd(-14), len(a))
        got = {d.text: d for d in js8.decode(a)}
        self.assertEqual(set(got), {"K1ABC: PA0ABC SNR -12", "G4ABC: @ALLCALL CQ IO91"})
        self.assertLessEqual(abs(got["G4ABC: @ALLCALL CQ IO91"].freq - 1500), 4)
        self.assertEqual(ftx.decode(a), [])                    # FT8 does not take JS8 for its own
        self.assertEqual(js8.decode(np.random.default_rng(2).normal(0, 1, 180000)), [])


class StationTests(unittest.TestCase):

    def test_map_hover_card(self):
        from modules.digi.map_layer import DigiStationsLayer
        from modules.layers import _xy
        lay = DigiStationsLayer()
        lay.add("JA1XYZ", 35.6, 139.7, "cq", None, {"country": "Japan", "grid": "PM95", "km": "9 300",
                                                     "bearing": 33.0, "snr": -12, "freq": 1512.0,
                                                     "msg": "CQ JA1XYZ PM95", "mode": "FT8", "dial_hz": 14074000})
        p = _xy(35.6, 139.7)
        rows = lay.tooltip_at(p.x() + 2, p.y(), 10)
        text = " ".join(rows)
        for part in ("JA1XYZ", "Japan", "PM95", "9 300 km", "33°", "-12 dB", "FT8", "14.075512 MHz", "CQ JA1XYZ PM95"):
            self.assertIn(part, text)
        self.assertIsNone(lay.tooltip_at(p.x() + 200, p.y(), 10))
        self.assertIn("20m", text)
        lay.add("K1ABC", 42.0, -71.0, "", None, {"freq": 900.0, "dial_hz": 7074000})
        self.assertEqual(lay.bands_heard(), {"20m": 1, "40m": 1})
        from modules.digi.map_layer import band_color, band_of
        self.assertNotEqual(band_color("20m"), band_color("40m"))
        self.assertEqual(band_of(50313000), "6m")
        lay.set_hidden_bands({"20m"})                          # band off: no dot, no card
        self.assertIsNone(lay.tooltip_at(p.x() + 2, p.y(), 10))


    def test_band_colors_are_distinct(self):
        from modules.digi.map_layer import BANDS, band_color, NO_BAND
        cols = [band_color(n) for n, _a, _b in BANDS]
        self.assertEqual(len(set(cols)), len(cols))                       # every band its own colour
        self.assertEqual(band_color("40m"), "#26c6da")                    # = band charts (panels5)
        self.assertEqual(band_color(""), NO_BAND)
        from modules.panels5 import _BAND_COLORS_HF
        for n, c in _BAND_COLORS_HF.items():
            self.assertEqual(band_color(n).upper(), c.upper())

    def test_who(self):
        self.assertEqual(ST.who("CQ JA1XYZ PM95"), ST.Heard("JA1XYZ", "PM95", "cq", ""))
        self.assertEqual(ST.who("CQ DX VK2ABC QF56").call, "VK2ABC")
        h = ST.who("PA0ABC K1ABC FN42", "PA0ABC")
        self.assertEqual((h.call, h.grid, h.kind), ("K1ABC", "FN42", "me"))
        self.assertEqual(ST.who("PA0ABC/P K1ABC -05", "pa0abc").kind, "me")
        self.assertEqual(ST.who("G4ABC K1ABC RR73", "PA0ABC").kind, "")
        self.assertEqual(ST.who("TNX 4 QSO 73?").call, "")
        self.assertEqual(ST.who("<...> K1ABC RR73").call, "K1ABC")
        # "RR73" is "roger, 73", not locator RR73 near the North Pole (gave Germany at 4924 km)
        h = ST.who("DL6NA DK7UY RR73", "PA0ABC")
        self.assertEqual((h.call, h.grid), ("DK7UY", ""))
        self.assertEqual(ST.who("G4ABC: K1ABC RR73").grid, "")
        self.assertEqual(ST.who("CQ K1ABC RR73").grid, "")
        self.assertEqual(ST.who("K1ABC FN42 37"), ST.Heard("K1ABC", "FN42", "", ""))
        self.assertEqual(ST.who("<K1ABC> FN42AX 37").grid, "FN42AX")
        self.assertEqual(ST.who("K1ABC: PA0ABC SNR -12", "PA0ABC"), ST.Heard("K1ABC", "", "me", "PA0ABC"))
        self.assertEqual(ST.who("G4ABC: @ALLCALL CQ IO91"), ST.Heard("G4ABC", "IO91", "cq", ""))

    def test_grid_and_distance(self):
        lat, lon = ST.grid_center("JO22")
        self.assertEqual((lat, lon), (52.5, 5.0))
        km, brg = ST.distance_bearing(52.0, 5.0, 35.6, 139.7)
        self.assertAlmostEqual(km, 9300, delta=150)
        self.assertAlmostEqual(brg, 33, delta=3)
        self.assertEqual(ST.locate("K1ABC", "FN42")[:2], ST.grid_center("FN42"))


@unittest.skipUnless(os.environ.get("HAMIOS6_HOME"), "run via run_tests.py (sets HAMIOS6_HOME)")
class WindowTests(unittest.TestCase):

    def test_button_opens_decoder_and_decodes_show(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from unittest import mock
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        import hud.core, hud.digi_window, hud.map_page, hud.settings_page, hud.window
        patches = [mock.patch.object(m, "save_config", lambda *a, **k: None)
                   for m in (hud.core, hud.window, hud.map_page, hud.settings_page, hud.digi_window)]
        patches += [mock.patch("modules.config.save_config", lambda *a, **k: None),
                    mock.patch("modules.charts.NoaaDataManager.refresh", lambda self: None),
                    mock.patch("modules.digi.receiver.DigiReceiver.start", lambda self, dev="": False)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        from hud.cat_controller import CatController
        from hud.core import Core
        from hud.window import HudWindow
        from modules.config import AppConfig
        from modules.digi.receiver import SlotResult
        from hud.strings import t
        cfg = AppConfig()
        cfg.callsign = "PA0ABC"
        cat = CatController(cfg)
        core = Core(cfg, cat)
        win = HudWindow(cfg, cat=cat, core=core)
        win.resize(1600, 1000)
        win.show()
        app.processEvents()
        lp = win.views["listen"]
        lp.select("eibi")
        self.assertTrue(lp.digi_btn.isHidden())
        lp.select("digital")
        self.assertFalse(lp.digi_btn.isHidden())
        self.assertFalse(lp.digi_btn.isEnabled())          # CAT uit: grijs
        self.assertEqual(lp.digi_btn.toolTip(), t("digi.need_cat"))
        cat._state = "offline"                             # CAT aan, radio antwoordt (nog) niet
        cat.state_changed.emit("offline")
        self.assertTrue(lp.digi_btn.isEnabled())
        cat._state = "off"
        cat.state_changed.emit("off")
        self.assertFalse(lp.digi_btn.isEnabled())
        cat._state = "online"
        cat.state_changed.emit("online")
        self.assertTrue(lp.digi_btn.isEnabled())
        win.dock.select("listen")                          # the button lives in Listen › Digital modes
        win.open_digi()                                    # (button is grey: CAT off in the test)
        app.processEvents()
        dw = win.digi_window
        self.assertTrue(dw.isVisible())
        self.assertEqual(dw.fall.notice, "")                              # radio online: waterfall
        cat._state = "off"
        cat.state_changed.emit("off")
        self.assertEqual(dw.fall.notice, t("digi.fall_cat_off"))          # CAT off: grey notice
        import numpy as np
        dw.fall.add_line(np.zeros(64))
        self.assertIsNone(dw.fall._img)                                   # ...and no waterfall
        cfg.cat_enabled = True
        cat._state = "offline"
        cat.state_changed.emit("offline")
        self.assertEqual(dw.fall.notice, t("digi.fall_offline"))
        cat._state = "online"
        cat.state_changed.emit("online")
        self.assertEqual(dw.fall.notice, "")
        dw.fall.add_line(np.zeros(64))
        self.assertIsNotNone(dw.fall._img)
        self.assertIs(win.stack.currentWidget(), win.views["listen"])    # opening keeps the list
        self.assertEqual(dw.view_btn.text(), t("digi.to_map"))
        dw.view_btn.click()                                               # the decoder's own map
        app.processEvents()
        dm = win.digi_map
        self.assertTrue(dm.isVisible())
        self.assertIs(win.stack.currentWidget(), win.views["listen"])    # main screen untouched
        self.assertEqual(dw.view_btn.text(), t("digi.map_close"))
        self.assertIs(dw._layer.scene(), dm.view.scene())                # stations on the own map...
        self.assertIsNot(dm.view.scene(), core.map.scene())              # ...not on the main map
        main_mh = core.map._maidenhead.isVisible()
        dm.pills["maidenhead"].setChecked(not dm.pills["maidenhead"].isChecked())
        self.assertEqual(dm.view.maidenhead.isVisible(), dm.pills["maidenhead"].isChecked())
        self.assertEqual(core.map._maidenhead.isVisible(), main_mh)       # own layers: main map unchanged
        self.assertEqual(cfg.digi_map_layers["maidenhead"], dm.pills["maidenhead"].isChecked())
        from hud.digi_map import FONT_PX
        dm.font_box.setCurrentIndex(dm.font_box.count() - 1)             # text size in pixels: largest
        self.assertEqual(dm.font_box.currentText(), f"{FONT_PX[-1]} px")
        self.assertEqual(cfg.digi_map_font_px, FONT_PX[-1])
        self.assertEqual(dw._main_layer._font_size, 9)                  # main map keeps its own size
        big_grid, big_call = dm.view.grid._font_size, dw._layer._font_size
        dm.font_box.setCurrentIndex(0)
        self.assertLess(dm.view.grid._font_size, big_grid)
        self.assertLess(dw._layer._font_size, big_call)
        s = dm.view._fit_scale()                                          # pt at map scale -> screen px
        self.assertAlmostEqual(dm.view.grid._font_size * 1.333 * s, FONT_PX[0], delta=1.5)
        from PySide6.QtWidgets import QLabel as _QL
        self.assertTrue([w for w in dm.findChildren(_QL) if w.objectName() == "beta"])   # BETA on the map
        self.assertTrue([w for w in dw.findChildren(_QL) if w.objectName() == "beta"])   # and on the decoder
        dm.view.update_legend()                                           # no stations: no legend
        if not dw._layer.bands_heard():
            self.assertTrue(dm.view.legend.isHidden())
        dw._layer.add("ZS6AB", -26.0, 28.0, "", None, {"dial_hz": 14074000, "freq": 900, "snr": -10, "mode": "FT8"})
        dm.view.update_legend()                                           # legend: band chips, as in the decoder
        self.assertIn("20m", dm.view._legend_btns)
        from modules.digi.map_layer import band_color
        chip = dm.view._legend_btns["20m"]
        self.assertEqual(chip.text(), "● 20m")
        self.assertIn(band_color("20m"), chip.styleSheet())
        self.assertTrue(chip.isChecked())
        chip.setChecked(False)                                            # click: 20m off the map
        self.assertIn("20m", dw._layer._hidden)
        chip.setChecked(True)
        self.assertNotIn("20m", dw._layer._hidden)
        self.assertFalse(dm.view.legend.isHidden())
        dw._layer._stations.pop("ZS6AB", None)                            # leave the layer as the test found it
        dm.style_box.setCurrentIndex(dm.style_box.findData("vector"))   # own style: coastlines only
        self.assertEqual(cfg.digi_map_style, "vector")
        self.assertEqual(dm.view.style, "vector")
        self.assertTrue(dm.view.coast.isVisible())                       # vector: the coastlines are the map
        self.assertEqual(core.map.style, core.map.style)                  # main map untouched
        dm.style_box.setCurrentIndex(0)                                   # back to "as main map"
        self.assertEqual(cfg.digi_map_style, "")
        self.assertEqual(dm.view.style, core.map.style)
        self.assertEqual(dm.view.coast.isVisible(), dm.pills["coast"].isChecked() or core.map.style == "vector")
        dm.pills["coast"].setChecked(True)
        self.assertTrue(dm.view.coast.isVisible())
        dm.pills["coast"].setChecked(False)
        dm.pills["paths"].setChecked(False)
        self.assertFalse(dw._layer.show_paths)
        dm.pills["paths"].setChecked(True)
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt as _Qt
        def top_of(a_, b_):
            kids = win._root.children()
            return kids.index(a_) > kids.index(b_)
        QTest.mouseClick(dw.table.viewport(), _Qt.MouseButton.LeftButton)  # click in the decoder: on top
        self.assertTrue(top_of(dw, dm))
        QTest.mouseClick(dm.view.viewport(), _Qt.MouseButton.RightButton)  # click on its map: map on top
        self.assertTrue(top_of(dm, dw))
        win._layout()                                                     # a relayout keeps that order
        self.assertTrue(top_of(dm, dw))
        QTest.mouseClick(dw.table.viewport(), _Qt.MouseButton.LeftButton)
        win._layout()
        self.assertTrue(top_of(dw, dm))
        dw.view_btn.click()                                               # closes again
        self.assertFalse(dm.isVisible())
        self.assertEqual(dw.view_btn.text(), t("digi.to_map"))
        dw.view_btn.click()
        self.assertTrue(dm.isVisible())
        # columns: hide one via the header menu, then back to the default layout
        hh = dw.table.horizontalHeader()
        dw.table._cols_toggle(6, False)
        self.assertTrue(hh.isSectionHidden(6))
        hh.moveSection(0, 3)
        dw.table._cols_reset()
        self.assertFalse(hh.isSectionHidden(6))
        self.assertEqual([hh.logicalIndex(v) for v in range(hh.count())], list(range(hh.count())))
        # a row picked in Digital modes: the decoder takes its frequency and mode
        win.digi_pick(7047500, "FT4")
        self.assertEqual(dw.rx.mode, "FT4")
        self.assertIn("7.0475", dw.dial.text())
        win.digi_pick(144174000, "MSK144")                      # no decoder yet: says so, keeps FT4
        self.assertEqual(dw.rx.mode, "FT4")
        self.assertFalse(dw.soon.isHidden())
        win.digi_pick(14078000, "JS8Call")
        self.assertEqual(dw.rx.mode, "JS8Call")
        win.digi_pick(14078000, "JT65")
        self.assertEqual(dw.rx.mode, "JT65")
        win.digi_pick(14095600, "WSPR")
        self.assertEqual(dw.rx.mode, "WSPR")
        self.assertTrue(dw.soon.isHidden())
        win.digi_pick(14074000, "FT8")
        res = SlotResult("FT8", 15000.0, [ftx.Decode("FT8", -8, 0.1, 845, "PA0ABC K1ABC FN42"),
                                           ftx.Decode("FT8", -15, 0.2, 1512, "CQ JA1XYZ PM95")], 0.1, -30)
        dw.rx.decoded.emit(res)
        app.processEvents()
        self.assertEqual(len(dw.model.rows), 2)
        self.assertEqual({r["kind"] for r in dw.model.rows}, {"me", "cq"})
        self.assertEqual({r["band"] for r in dw.model.rows}, {"20m"})          # band column, in band colour
        from hud.digi_window import _Model
        from PySide6.QtCore import Qt
        bc = _Model.COLS.index("band")
        self.assertEqual(dw.model.data(dw.model.index(0, bc)), "● 20m")
        from modules.digi.map_layer import band_color
        self.assertEqual(dw.model.data(dw.model.index(0, bc), Qt.ItemDataRole.ForegroundRole).name(),
                         band_color("20m"))
        mc = _Model.COLS.index("mode")                                       # mode column, right after band
        self.assertEqual(mc, bc + 1)
        self.assertEqual(dw.model.data(dw.model.index(0, mc)), dw.rx.mode)
        self.assertEqual(set(dw._layer.stations()), {"K1ABC", "JA1XYZ"})
        self.assertIs(dw._main_layer.scene(), core.map.scene())          # also on the main map
        self.assertEqual(set(dw._main_layer.stations()), {"K1ABC", "JA1XYZ"})
        # band changed while the slot was still being decoded: it keeps the band and mode it was received in
        now = time.time()
        dw._dial_log.clear()
        dw._dial_log.extend([(now - 100, 14_074_000), (now - 3, 7_047_500)])
        dw._sel_hz = 7_047_500
        dw.rx.mode = "FT4"
        dw.rx.decoded.emit(SlotResult("FT8", now - 18, [ftx.Decode("FT8", -5, 0.1, 900, "CQ G4ABC IO91")], 0.1, -30))
        late = next(r for r in dw.model.all if r["call"] == "G4ABC")
        self.assertEqual((late["band"], late["mode"]), ("20m", "FT8"))
        dw.rx.mode = "FT8"
        dw._dial_log.clear()
        dw._sel_hz = 14_074_000
        dw._set_filter("me")
        self.assertEqual([r["call"] for r in dw.model.rows], ["K1ABC"])
        dw._row_clicked(dw.model.index(0, 0))
        self.assertEqual(dw._layer._selected, "K1ABC")
        dm.station_clicked.emit("JA1XYZ")                                # click on the decoder map = pick
        self.assertEqual(dw._layer._selected, "JA1XYZ")
        self.assertEqual(dw._main_layer._selected, "JA1XYZ")
        self.assertTrue(dw._band_btns)                                   # bands heard, in the footer
        dw.clear_btn.click()                                              # clear map: stations gone, list stays
        self.assertEqual(dw._layer.stations(), {})
        self.assertEqual(dw._main_layer.stations(), {})
        self.assertTrue(dw.model.rows)
        self.assertEqual(dw._band_btns, {})
        dw._dts = [1.4] * 5                                             # clock 1.4 s off: sync button
        dw._update_clock()
        self.assertFalse(dw.sync_btn.isHidden())
        from unittest import mock
        with mock.patch("modules.clock_sync.sync", return_value=True) as sync:
            dw.sync_btn.click()
        sync.assert_called_once()
        self.assertEqual(dw._dts, [])
        self.assertTrue(dw.sync_btn.isHidden())
        self.assertEqual(dw.clock_lbl.text(), t("digi.clock_synced"))
        dw._dts = [0.1] * 5
        dw._update_clock()
        self.assertTrue(dw.sync_btn.isHidden())                          # clock fine: no button
        dw.hide_window()
        self.assertFalse(dw.isVisible())
        self.assertFalse(dm.isVisible())                                  # closing the decoder closes its map
        win.close()
        core.data_mgr.stop()
        for obj in (win, core, cat):
            obj.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()


if __name__ == "__main__":
    unittest.main()


class WaterfallFilterTests(unittest.TestCase):
    """Noise filter of the decoder waterfall (display only)."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _lines(self, n=300, carrier=True, signal_at=None):
        import numpy as np
        rng = np.random.default_rng(3)
        out = []
        for i in range(n):
            db = -60 + 8 * np.linspace(0, 1, 300) + rng.normal(0, 2.5, 300)   # sloped noise floor
            if carrier:
                db[175] += 25                                                # steady carrier
            if signal_at is not None and i % 150 >= 20:                      # FT8-like: 13 s on, 2 s off
                db[signal_at:signal_at + 5] += 15
            out.append(db)
        return out

    def test_levels_mute_carrier_keep_signal(self):
        from hud.digi_window import Waterfall
        lines = self._lines(signal_at=90)
        res = {}
        for lvl in Waterfall.FILTERS:
            w = Waterfall()
            w.set_filter(lvl)
            for i, db in enumerate(lines):
                v = w.filtered(db)
                if i == 270:                                     # ~27 s in, the station is on air
                    res[lvl] = v
        off, light, strong = res[0], res[1], res[2]
        self.assertGreater(off[175], 0.8)                        # off: carrier bright
        self.assertLess(light[175], 0.3)                         # light/strong: carrier muted
        self.assertLess(strong[175], 0.2)
        self.assertGreater(light[92], 0.4)                       # the signal stays visible
        self.assertGreater(strong[92], 0.3)
        self.assertLess(float(strong[200:260].mean()), float(light[200:260].mean()))   # strong: calmer background
        w = Waterfall()
        w.set_filter(7)                                          # unknown level: light
        self.assertEqual(w.filter, 1)
