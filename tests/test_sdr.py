"""SDR (modules/sdr, hud/sdr_window): driver structs, DSP per mode, library folder, frequency list, window."""

import ctypes
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.sdr import dsp


def _tone(audio: np.ndarray) -> float:
    a = audio[len(audio) // 3:]
    spec = np.abs(np.fft.rfft(a * np.hanning(len(a))))
    f = np.fft.rfftfreq(len(a), 1 / dsp.AUDIO_RATE)
    return float(f[np.argmax(spec[5:]) + 5])


class StructTests(unittest.TestCase):
    def test_sdrplay_layout_matches_the_c_headers(self):
        """Sizes and offsets as MSVC x64 gives them for sdrplay_api*.h 3.15."""
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            self.skipTest("64-bit layout")
        from modules.sdr import sdrplay as S
        sizes = {"DeviceT": 96, "DevParamsT": 64, "RxChannelParamsT": 144, "TunerParamsT": 72,
                 "ControlParamsT": 32, "CallbackFnsT": 24}
        for name, size in sizes.items():
            self.assertEqual(ctypes.sizeof(S.SIZES[name]), size, name)
        self.assertEqual(S.DevParamsT.rspDxParams.offset, 52)
        self.assertEqual(S.RxChannelParamsT.ctrlParams.offset, 72)
        self.assertEqual(S.RxChannelParamsT.rspDxTunerParams.offset, 140)
        self.assertEqual(S.TunerParamsT.rfFreq.offset, 40)
        self.assertEqual(S.ControlParamsT.agc.offset, 8)
        self.assertEqual(S.DeviceT.dev.offset, 88)

    def test_lna_states(self):
        from modules.sdr.sdrplay import lna_states
        self.assertEqual(lna_states(7, 7e6), 28)        # RSPdx-R2 on HF
        self.assertEqual(lna_states(7, 1.2e9), 19)
        self.assertEqual(lna_states(255, 7e6), 7)       # RSP1A below 60 MHz
        self.assertEqual(lna_states(255, 145e6), 10)


class DspTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from modules.sdr.devices import DeviceInfo, TestDevice
        fs = 1_024_000
        dev = TestDevice(DeviceInfo("test", 0, "", "t"))
        dev.rate, dev.freq = fs, 7_100_000
        cls.fs = fs
        cls.st = {m: off for m, off, _ in dev.stations()}
        blocks = []
        dev._cb = blocks.append
        # run the generator synchronously: 1.2 s in 50 ms blocks
        import threading
        dev._stop = threading.Event()
        t0 = time.perf_counter()
        dev.start(blocks.append)
        while sum(len(b) for b in blocks) < fs * 1.2 and time.perf_counter() - t0 < 10:
            time.sleep(0.05)
        dev.stop()
        cls.blocks = blocks

    def _run(self, mode, station):
        d = dsp.Demod(self.fs)
        d.set(offset=self.st[station], mode=mode)
        out = np.concatenate([d.process(b) for b in self.blocks])
        return d, out

    def test_every_mode_gives_its_tone(self):
        for mode, station, hz in (("AM", "AM", 800), ("SAM", "AM", 800), ("FM", "FM", 800), ("USB", "USB", 1000),
                                  ("LSB", "LSB", 1200), ("CW", "CW", 700)):
            d, out = self._run(mode, station)
            self.assertGreater(len(out), dsp.AUDIO_RATE)
            self.assertAlmostEqual(_tone(out), hz, delta=15, msg=mode)

    def test_wrong_sideband_is_quiet(self):
        _d, right = self._run("USB", "USB")
        d = dsp.Demod(self.fs)
        d.set(offset=self.st["USB"], mode="LSB")
        np.concatenate([d.process(b) for b in self.blocks])
        self.assertLess(d.level_db, -75)                 # only noise in the other sideband
        self.assertGreater(_d.level_db, -60)

    def test_squelch_mutes(self):
        d = dsp.Demod(self.fs)
        d.set(offset=self.st["USB"] + 200_000, mode="USB")    # nothing there
        d.squelch_db = -80
        out = np.concatenate([d.process(b) for b in self.blocks])
        self.assertEqual(float(np.max(np.abs(out))), 0.0)

    def test_decimation_plans(self):
        for fs in (250_000, 1_024_000, 2_000_000, 2_048_000, 2_400_000, 8_000_000, 10_000_000):
            d, st = dsp.plan(fs, 44_000)
            self.assertTrue(all(s <= 8 for s in st))
            self.assertEqual(int(np.prod(st)) if st else 1, d)
            self.assertGreaterEqual(fs / d, 44_000)

    def test_wfm_runs(self):
        x = (np.random.default_rng(1).standard_normal(200_000) * 0.01).astype(np.complex64)
        d = dsp.Demod(2_000_000)
        d.set(mode="WFM")
        out = np.concatenate([d.process(x[i:i + 50_000]) for i in range(0, len(x), 50_000)])
        self.assertAlmostEqual(len(out), 0.1 * dsp.AUDIO_RATE, delta=600)


class LibTests(unittest.TestCase):
    def test_find_and_copy_from_an_installation(self):
        from modules.sdr import libs
        with tempfile.TemporaryDirectory() as root:
            # Windows: searched in SDR program folders; macOS/Linux: in the library folders themselves
            inst = os.path.join(root, "SDR Software", "SDRplay", "API", "x64") if sys.platform == "win32" else root
            os.makedirs(inst, exist_ok=True)
            name = libs.NAMES["sdrplay"][0]
            open(os.path.join(inst, name), "wb").close()
            found = libs.find_sources([root])
            self.assertTrue(found["sdrplay"] and found["sdrplay"][0].endswith(name))
            self.assertEqual(found["hackrf"], [])
            old = libs.LIB_DIR
            libs.LIB_DIR = os.path.join(root, "lib")
            try:
                done = libs.copy_in(found)                # an empty file does not load: not copied
                self.assertEqual(done["sdrplay"], "")
            finally:
                libs.LIB_DIR = old


class FreqTests(unittest.TestCase):
    def test_save_load_and_format(self):
        from modules.sdr import freqs as SF
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.json")
            self.assertEqual(len(SF.load(p)), len(SF.EXAMPLES))     # no file: examples
            SF.save([{"name": "x", "hz": 7_074_000, "mode": "USB", "bw": 3000, "group": "HF", "note": ""}], p)
            self.assertEqual(SF.load(p)[0]["hz"], 7_074_000)
        self.assertEqual(SF.fmt_khz(7_130_000), "7.130,000")
        self.assertEqual(SF.fmt_khz(145_800_000), "145.800,000")

    def test_parse_freq(self):
        from hud.sdr_window import parse_freq
        self.assertEqual(parse_freq("7130"), 7_130_000)
        self.assertEqual(parse_freq("7130,5"), 7_130_500)
        self.assertEqual(parse_freq("145.8M"), 145_800_000)
        self.assertEqual(parse_freq("145,800 MHz"), 145_800_000)
        self.assertEqual(parse_freq("7130000"), 7_130_000)
        self.assertIsNone(parse_freq("abc"))


class AntennaPowerTests(unittest.TestCase):
    """5 V on the antenna comes back only for the very receiver it was switched on for."""

    def test_per_receiver(self):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        _app = QApplication.instance() or QApplication([])
        from modules.sdr.devices import Control, Device, DeviceInfo

        class Dongle(Device):
            kind = "rtlsdr"

            def __init__(self, info):
                super().__init__(info)
                self.controls = [Control("biast", "sdr.c.biast", "toggle", False), Control("ragc", "sdr.c.ragc", "toggle", False)]

            def set_control(self, key, value):
                self.control(key).value = value

        with mock.patch("hud.sdr_window.save_config"):
            from hud.sdr_window import SdrWindow
            from modules.config import AppConfig
            core = mock.Mock()
            core.cfg = AppConfig()
            core.cfg.sdr_controls = {"rtlsdr": {"biast": True}}              # as older versions kept it
            w = SdrWindow(core)
            self.addCleanup(w.deleteLater)

            def plug(serial):
                info = DeviceInfo("rtlsdr", 0, serial, "RTL-SDR")
                dev = Dongle(info)

                def start(_info, _rate):
                    w.eng.dev = dev
                    return dev
                with mock.patch.object(w, "_info", return_value=info), mock.patch.object(w.eng, "start", start), \
                        mock.patch.object(w.eng, "tune"), mock.patch.object(w, "_start_audio"), \
                        mock.patch("hud.listen_source.set_engine"):
                    self.assertTrue(w.start())
                return dev
            self.assertFalse(plug("A17").control("biast").value)
            w._set_control("biast", True)
            w._set_control("ragc", True)
            other = plug("B42")
            self.assertFalse(other.control("biast").value)
            self.assertTrue(other.control("ragc").value)                     # the rest stays per type
            self.assertTrue(plug("A17").control("biast").value)
            self.assertFalse(plug("00000001").control("biast").value)        # factory serial: not unique
            w._set_control("biast", True)
            self.assertFalse(plug("00000001").control("biast").value)
            w.eng.dev = None


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_test_signal_end_to_end(self):
        from unittest import mock
        with mock.patch("hud.sdr_window.save_config"), mock.patch("modules.sdr.freqs.save"):
            from hud.sdr_window import SdrWindow
            from modules.config import AppConfig
            core = mock.Mock()
            core.cfg = AppConfig()
            w = SdrWindow(core)
            self.addCleanup(w.deleteLater)
            self.addCleanup(w.stop)
            w.resize(1300, 860)
            w.open()                                                # scans, shows, starts the timer
            w.dev_cb.setCurrentIndex(w.dev_cb.findData("test:0"))
            self.assertTrue(w.start(), w.eng.error)
            self.assertTrue(w.eng.running)
            self.assertTrue(any(c.key == "noise" for c in w.eng.dev.controls))   # receiver card from controls
            w.set_mode("AM")
            st = {m: off for m, off, _ in w.eng.dev.stations()}
            w.tune_to(int(w.eng.center + st["AM"]))
            t0 = time.time()
            while time.time() - t0 < 1.5:
                self.app.processEvents()
                time.sleep(0.02)
            self.assertEqual(w.eng.error, "")
            self.assertGreater(w.eng.demod.level_db, -50)          # the AM station is in the passband
            self.assertIsNotNone(w.pano._img)                      # waterfall drawn
            n = len(w.entries)
            w.save_current()                                        # + Save: form with an empty name
            self.assertFalse(w.form.isHidden())
            self.assertEqual(w.f_name.text(), "")
            self.assertEqual(len(w.entries), n)                     # nothing saved yet
            w.f_name.setText("Test AM")
            w._form_save()
            self.assertEqual(len(w.entries), n + 1)
            new = next(x for x in w.entries if x["name"] == "Test AM")
            self.assertEqual((new["mode"], new["bw"]), ("AM", int(w.eng.demod.bw)))
            self.assertTrue(any(m[3] is new for m in w.pano.markers))   # a flag in the waterfall
            w.edit_entry(new)                                       # change it
            w.f_name.setText("Changed")
            w.f_bw.setValue(6000)
            w._form_save()
            self.assertEqual((new["name"], new["bw"]), ("Changed", 6000))
            w.cfg.sdr_freq_sort = "freq"
            w._sort_clicked(0)                                      # by name
            names = [x["name"].lower() for x in w._shown]
            self.assertEqual(names, sorted(names))
            w._sort_clicked(0)                                      # again: reversed
            self.assertEqual([x["name"].lower() for x in w._shown], sorted(names, reverse=True))
            w.table.selectRow(w._shown.index(new))
            w._delete_clicked()                                     # first click arms
            self.assertIn(new, w.entries)
            w._delete_clicked()                                     # second deletes
            self.assertNotIn(new, w.entries)
            e = next(x for x in w.entries if x["mode"] == "WFM")
            w.tune_entry(e)                                         # a list entry: mode, bandwidth, frequency
            self.assertEqual(w.mode, "WFM")
            self.assertEqual(w.eng.vfo, e["hz"])
            w.stop()
            self.assertFalse(w.eng.running)
            self.assertEqual(core.cfg.sdr_freq, e["hz"])           # the last frequency is kept on stop
            self.assertEqual(core.cfg.sdr_mode, "WFM")


class FmBroadcastTests(unittest.TestCase):
    """WFM: stereo from the 19 kHz pilot and RDS on 57 kHz, from a generated multiplex."""

    @staticmethod
    def _groups(ps, rt, pi=0x8204, pty=10):
        out = []
        for seg in range(4):
            b = (1 << 10) | (pty << 5) | (1 << 3) | seg
            out.append((pi, b, 0xE0CD, (ord(ps[seg * 2]) << 8) | ord(ps[seg * 2 + 1]), "C"))
        rt = rt.ljust(((len(rt) + 3) // 4) * 4)
        for seg in range(len(rt) // 4):
            b = (2 << 12) | (1 << 10) | (pty << 5) | seg
            c = (ord(rt[seg * 4]) << 8) | ord(rt[seg * 4 + 1])
            d = (ord(rt[seg * 4 + 2]) << 8) | ord(rt[seg * 4 + 3])
            out.append((pi, b, c, d, "C"))
        return out

    def _iq(self, fs, secs, stereo=True):
        from modules.sdr import rds as R
        n = int(fs * secs)
        t = np.arange(n) / fs
        th = 2 * np.pi * 19_000 * t
        left, right = 0.8 * np.sin(2 * np.pi * 1000 * t), 0.8 * np.sin(2 * np.pi * 3000 * t)
        m = 0.9 * (left + right) / 2
        if stereo:
            m = m + 0.9 * (left - right) / 2 * np.sin(2 * th) + 0.1 * np.sin(th)
        nb = int(secs * 1187.5) + 2
        bits = []
        while len(bits) < nb:
            for a, b, c, d, ck in self._groups("HAMIOS  ", "Stereo and RDS test"):
                for info, kind in ((a, "A"), (b, "B"), (c, ck), (d, "D")):
                    w = R.encode_block(info, kind)
                    bits += [(w >> (25 - i)) & 1 for i in range(26)]
        diff = np.cumsum(bits[:nb]) % 2                        # differential encoding
        sym = np.stack([2 * diff - 1, -(2 * diff - 1)], 1).reshape(-1)   # biphase
        base = sym[np.minimum((t * 2375).astype(int), len(sym) - 1)].astype(float)
        k = int(fs / 2375 / 2) | 1
        base = np.convolve(base, np.ones(k) / k, mode="same")
        m = m + 0.04 * base * np.sin(3 * th)
        rng = np.random.default_rng(5)
        ph = 2 * np.pi * 75_000 * np.cumsum(m) / fs
        return (np.exp(1j * ph) + 0.01 * (rng.standard_normal(n) + 1j * rng.standard_normal(n))).astype(np.complex64)

    def _run(self, iq, fs, stereo=True):
        d = dsp.Demod(fs)
        d.set(mode="WFM", bw=180_000)
        d.set_stereo(stereo)
        blk = int(fs * 0.06)
        out = np.concatenate([d.process(iq[i:i + blk]) for i in range(0, len(iq), blk)])
        return d, out

    @staticmethod
    def _ratio_db(a, hz1, hz2):
        f = np.fft.rfftfreq(len(a), 1 / dsp.AUDIO_RATE)
        sp = np.abs(np.fft.rfft(a * np.hanning(len(a))))
        pk = lambda hz: sp[max(0, np.argmin(abs(f - hz)) - 2):np.argmin(abs(f - hz)) + 3].max()
        return 20 * np.log10(pk(hz1) / pk(hz2))

    def test_stereo_separation_and_rds(self):
        fs = 1_000_000
        d, out = self._run(self._iq(fs, 2.5), fs)
        self.assertEqual(out.shape[1], 2)
        self.assertTrue(d.wfm.stereo)
        a = out[len(out) // 3:]
        self.assertGreater(self._ratio_db(a[:, 0], 1000, 3000), 18)      # left: the 1 kHz tone
        self.assertGreater(self._ratio_db(a[:, 1], 3000, 1000), 18)      # right: the 3 kHz tone
        r = d.wfm.rds
        self.assertTrue(r.synced)
        self.assertEqual(r.pi, 0x8204)
        self.assertEqual(r.ps, "HAMIOS")
        self.assertEqual(r.rt, "Stereo and RDS test")
        self.assertEqual(r.pty_name, "Pop music")
        self.assertTrue(r.tp)

    def test_mono_without_pilot_or_when_switched_off(self):
        fs = 1_000_000
        d, out = self._run(self._iq(fs, 1.0, stereo=False), fs)
        self.assertFalse(d.wfm.stereo)
        self.assertTrue(np.allclose(out[:, 0], out[:, 1]))
        d, out = self._run(self._iq(fs, 1.0), fs, stereo=False)
        self.assertFalse(d.wfm.stereo)
        self.assertTrue(np.allclose(out[:, 0], out[:, 1]))

    def test_block_code(self):
        from modules.sdr import rds as R
        for kind in ("A", "B", "C", "C'", "D"):
            w = R.encode_block(0x1234, kind)
            self.assertEqual(R.block_kind(w), kind)
            self.assertIsNone(R.block_kind(w ^ (1 << 7)))     # one wrong bit: rejected
        self.assertEqual(R.rds_char(0x82), "é")
        self.assertEqual(R.rds_char(0x41), "A")


class SourceSwitchTests(unittest.TestCase):
    """TRX | SDR per frequency: remembered, last choice as default, decoder input from the SDR."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_per_frequency_and_last_used(self):
        from types import SimpleNamespace
        from hud import listen_source as LS
        cfg = SimpleNamespace(listen_source={})
        LS.bind(cfg)
        try:
            with mock.patch("modules.config.save_config"):
                self.assertEqual(LS.source_for(14_074_000), LS.CAT)
                self.assertEqual(LS.toggle(14_074_000), LS.SDR)
                self.assertEqual(LS.source_for(14_074_040), LS.SDR)      # same frequency (100 Hz)
                self.assertEqual(LS.source_for(7_074_000), LS.CAT)       # every switch on its own
                LS.set_source(7_074_000, LS.SDR)
                LS.set_source(7_074_000, LS.CAT)
                self.assertEqual(LS.source_for(14_074_000), LS.SDR)      # own choice stays
                self.assertEqual(cfg.listen_source, {"14074000": "sdr"})
        finally:
            LS.bind(None)

    def test_radio_mode_to_sdr_mode(self):
        from hud.sdr_window import radio_to_sdr_mode as M
        self.assertEqual(M("FM", 89_300_000), "WFM")
        self.assertEqual(M("FM", 29_600_000), "FM")
        self.assertEqual(M("AM/USB", 5_000_000), "AM")
        self.assertEqual(M("LSB", 3_700_000), "LSB")
        self.assertEqual(M("FT8", 14_074_000), "USB")
        self.assertEqual(M("", 14_074_000), "")

    def test_s_meter_scale(self):
        from hud.sdr_window import s_text
        self.assertEqual(s_text(1), "S0")
        self.assertEqual(s_text(4), "S1")
        self.assertEqual(s_text(52), "S9")
        self.assertEqual(s_text(72), "S9+20")

    def test_decoder_listens_to_sdr(self):
        from modules.digi.receiver import DigiReceiver, SDR_RATE
        eng = type("E", (), {"taps": []})()
        rx = DigiReceiver()
        got = []
        rx.taps.append(lambda x: got.append(len(x)))
        self.assertTrue(rx.start_sdr(eng))
        self.assertTrue(rx.from_sdr and rx.is_running())
        self.assertEqual(rx.rate, SDR_RATE)
        eng.taps[0](np.zeros(480, np.float32))                         # engine delivers 10 ms
        self.assertEqual(got, [480])
        rx.stop()
        self.assertEqual(eng.taps, [])
        self.assertFalse(rx.from_sdr)


class RadioInfoTests(unittest.TestCase):
    """Console › Radio info: Yaesu and Hamlib readouts per category."""

    def test_yaesu_readout(self):
        from modules.cat_status import read_yaesu
        answers = {"FA;": "07074000", "FB;": "14074000", "MD0;": "2", "FR;": "0", "FT;": "1",
                   "AG0;": "128", "GT0;": "3", "PA0;": "1", "RA0;": "0", "NB0;": "1", "BC0;": "0",
                   "PC;": "050", "KS;": "020", "KP;": "06", "IS0;": "+0100", "SM0;": "120",
                   "ID;": "0310", "AN0;": "2", "VD;": "0300"}
        res = dict(read_yaesu(lambda c: answers.get(c)))
        rx = dict(res["rx"])
        self.assertEqual(rx["VFO A"], "7.074000 MHz")
        self.assertEqual(rx["mode"], "USB")
        self.assertEqual(rx["split"], "on")
        self.assertEqual(rx["if_shift"], "+100 Hz")
        gain = dict(res["gain"])
        self.assertEqual(gain["af_gain"], "128  (50%)")
        self.assertEqual(gain["agc"], "slow")
        self.assertEqual(gain["preamp"], "AMP 1")
        self.assertEqual(dict(res["noise"])["nb"], "on")
        self.assertEqual(dict(res["tx"])["power"], "50 W")
        self.assertEqual(dict(res["cw"])["pitch"], "600 Hz")
        self.assertEqual(dict(res["radio"])["model"], "FT-950")
        self.assertNotIn("fm", res)                      # nothing answered: no empty category

    def test_cw_pitch_steps_per_radio(self):
        from modules.cat_status import cw_pitch, read_yaesu
        for model, kp, hz in (("0310", "08", 700), ("0251", "08", 700), ("0241", "03", 700), ("0570", "40", 700), ("", "40", 700)):
            self.assertEqual(cw_pitch(kp, model), hz, model)
        self.assertIsNone(cw_pitch(None, "0310"))
        res = dict(read_yaesu(lambda c: {"KP;": "08", "ID;": "0310"}.get(c)))
        self.assertEqual(dict(res["cw"])["pitch"], "700 Hz")

    def test_hamlib_readout(self):
        from modules.cat_status import read_hamlib
        replies = {"f": "14074000", "l AF": "0.5", "l AGC": "6", "u NB": "1", "l STRENGTH": "-54",
                   "t": "0"}
        res = dict(read_hamlib(lambda line: replies.get(line, "RPRT -11")))
        self.assertEqual(dict(res["gain"])["af_gain"], "50%")
        self.assertEqual(dict(res["gain"])["agc"], "auto")
        self.assertEqual(dict(res["noise"])["nb"], "on")
        self.assertEqual(dict(res["tx"])["ptt"], "RX")

    def test_radio_info_sheet(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from hud.radio_info import RadioInfo

        class Cat:
            connected = True
            def read_status(self):
                return [("gain", [("af_gain", "128  (50%)"), ("agc", "slow")]), ("radio", [("model", "FT-950")])]
        w = RadioInfo(Cat())
        for _ in range(100):
            app.processEvents()
            if w.grid.count():
                break
            time.sleep(0.02)
        self.assertEqual(w.grid.count(), 2)
        self.assertTrue(w.refresh_btn.isEnabled())
        self.assertIsNotNone(RadioInfo(None))            # no radio: a message, no crash


class SdrplayServiceTests(unittest.TestCase):
    """SDRplay service stopped: no receiver can be seen, and the window says why (not just 'none found')."""

    def test_stopped_service_is_reported(self):
        from unittest import mock
        from modules.sdr import devices, sdrplay
        with mock.patch.object(sdrplay, "_lib", return_value=object()), \
             mock.patch.object(sdrplay, "_open_api", side_effect=RuntimeError("SDRplay Open (service running?): Fail")), \
             mock.patch.object(sdrplay, "service_state", return_value="stopped"):
            found, problems = devices.list_devices()
        self.assertEqual(problems.get("sdrplay"), "service_stopped")
        self.assertEqual([d.kind for d in found if d.kind == "sdrplay"], [])
