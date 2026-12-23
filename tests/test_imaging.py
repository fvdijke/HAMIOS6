"""Picture modes (modules/imaging): SSTV and WEFAX — encode, add noise, decode."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.imaging import sstv, wefax
from modules.imaging.common import WORK_RATE, add_noise, fm_track, psnr, resample

R = WORK_RATE


def _test_rgb(h=256, w=320):
    yy, xx = np.mgrid[0:h, 0:w]
    return np.stack([xx * 255 // w, yy * 255 // h, ((xx // 40 + yy // 32) % 2) * 255], -1).astype(np.uint8)


def _fit(img, mode):
    yy = (np.arange(mode.height) * img.shape[0] / mode.height).astype(int)
    xx = (np.arange(mode.width) * img.shape[1] / mode.width).astype(int)
    return img[yy][:, xx]


def _up(x, k=4):
    """12 kHz -> 48 kHz, as a sound card delivers."""
    return np.interp(np.arange(len(x) * k) / k, np.arange(len(x)), x)


class SstvTests(unittest.TestCase):

    def test_vis_code_of_every_mode(self):
        for name, m in sstv.MODES.items():
            x = np.concatenate([np.zeros(3000), sstv.encode(_test_rgb(), name)[: int(1.2 * R)]])
            f = fm_track(add_noise(x, 10), R)
            hit = sstv.find_vis(f, R)
            self.assertIsNotNone(hit, name)
            self.assertEqual(hit[0].name, name)
            self.assertAlmostEqual(hit[1] / R, 3000 / R + 0.910, delta=0.004, msg=name)   # 610 ms header + 300 ms VIS

    def test_pictures_come_back(self):
        rng = np.random.default_rng(2)
        img = _test_rgb()
        # (mode, snr dB, sender clock ppm, minimum PSNR)
        for name, snr, ppm, want in (("Martin M1", 12, 0, 22), ("Scottie S1", 12, 300, 21),
                                     ("Robot 36", 15, -250, 17), ("PD 90", 12, 200, 19)):
            x = np.concatenate([np.zeros(4000), sstv.encode(img, name, clock_ppm=ppm), np.zeros(2000)])
            p = sstv.decode(add_noise(x, snr, rng), R)
            self.assertIsNotNone(p, name)
            self.assertEqual(p.mode.name, name)
            self.assertTrue(p.complete, name)
            self.assertGreater(p.sync_found, 0.9, name)
            self.assertAlmostEqual(p.slant_ppm, ppm, delta=30, msg=name)
            self.assertGreater(psnr(p.rgb, _fit(img, p.mode)), want, name)

    def test_signal_status_every_mode(self):
        """Missed the VIS code: the rhythm of the sync pulses still names the mode, and the sync
        pulses show the tuning (here 40 Hz too high)."""
        from modules.imaging.common import analytic
        rng = np.random.default_rng(4)
        for name in sstv.MODES:
            x = sstv.encode(_test_rgb(), name)
            t = np.arange(len(x)) / R
            x = np.real(analytic(x) * np.exp(2j * np.pi * 40 * t))
            f = fm_track(add_noise(x, 12, rng), R, smooth_n=3)[int(5 * R): int(13 * R)]
            st = sstv.signal_status(f, R)
            self.assertEqual(st["mode"], name)
            self.assertGreater(st["sstv"], 0.8, name)
            self.assertLess(abs(st["offset"] - 40), 15, name)
        st = sstv.signal_status(fm_track(rng.normal(0, 0.3, 8 * R), R, smooth_n=3), R)
        self.assertLess(st["sstv"], 0.3)
        self.assertIsNone(st["mode"])

    def test_signal_status_header(self):
        x = np.concatenate([np.zeros(3 * R), sstv.encode(_test_rgb(), "Martin M1")[: int(0.28 * R)]])
        st = sstv.signal_status(fm_track(add_noise(x, 15, np.random.default_rng(1)), R, smooth_n=3), R)
        self.assertEqual(st["tone"], "header")
        self.assertLess(abs(st["offset"]), 15)

    def test_start_halfway_every_mode(self):
        """Start pressed halfway a picture: mode by rhythm, lines straight and in the right colours."""
        rng = np.random.default_rng(6)
        img = _test_rgb()
        for name, m in sstv.MODES.items():
            x = sstv.encode(img, name, clock_ppm=150)
            cut = int((0.91 + sum(s[1] for s in m.lead) + 20.37 * m.group_s) * R)   # in the middle of a line
            x = add_noise(x[cut: cut + 20 * R], 14, rng)
            s = sstv.Stream(R, forced=True)
            p = None
            for i in range(0, len(x), 2 * R):
                s.feed(x[i:i + 2 * R])
                p = s.poll()
            self.assertIsNotNone(p, name)
            self.assertEqual(p.mode.name, name)
            self.assertFalse(p.vis_heard)
            first = 21 * m.lines_per_group                                          # first whole group after Start
            n = min(p.lines, m.height - first) - m.lines_per_group
            self.assertGreater(n, 12, name)
            want = _fit(img, m)[first: first + n]
            self.assertGreater(psnr(p.rgb[:n], want), 16, name)

    def test_start_then_next_picture(self):
        """The joined picture closes at the next VIS code, and that picture goes on in the same stream."""
        img = _test_rgb()
        a, b = sstv.encode(img, "Robot 36"), sstv.encode(img, "Robot 36")
        x = add_noise(np.concatenate([a[18 * R:], np.zeros(R), b, np.zeros(R)]), 18, np.random.default_rng(7))
        s = sstv.Stream(R, forced=True)
        for i in range(0, len(x), 2 * R):
            s.feed(x[i:i + 2 * R])
            s.poll()
        s.flush()
        s.poll()
        self.assertEqual([(p.vis_heard, p.closed) for p in s.pictures], [(False, True), (True, False)])
        self.assertTrue(100 < s.pictures[0].lines < 135, s.pictures[0].lines)
        self.assertFalse(s.forced)

    def test_start_closes_when_signal_stops(self):
        a = sstv.encode(_test_rgb(), "PD 120")
        x = add_noise(np.concatenate([a[-30 * R:], np.zeros(20 * R)]), 18, np.random.default_rng(8))
        s = sstv.Stream(R, forced=True)
        for i in range(0, len(x), 2 * R):
            s.feed(x[i:i + 2 * R])
            s.poll()
        self.assertEqual(len(s.pictures), 1)
        self.assertTrue(s.pictures[0].closed)
        self.assertTrue(100 < s.pictures[0].lines < 135, s.pictures[0].lines)

    def test_start_in_noise_finds_nothing(self):
        s = sstv.Stream(R, forced=True)
        s.feed(np.random.default_rng(9).normal(0, 0.3, 20 * R))
        self.assertIsNone(s.poll())
        self.assertTrue(s.forced)

    def test_no_picture_in_noise(self):
        self.assertIsNone(sstv.decode(np.random.default_rng(3).normal(0, 0.3, 5 * R), R))

    def test_stream_at_48k(self):
        img = _test_rgb(240, 320)
        x = _up(add_noise(np.concatenate([np.zeros(R), sstv.encode(img, "Robot 36"), np.zeros(R // 2)]), 20))
        s = sstv.Stream(48000)
        grew = []
        for i in range(0, len(x), 4800):
            s.feed(x[i:i + 4800])
            if i % (48000 * 4) == 0:
                p = s.poll()
                if p is not None:
                    grew.append(p.lines)
        s.flush()
        s.poll()
        self.assertTrue(grew and grew == sorted(grew) and grew[0] < 240, grew)   # the picture grows
        self.assertEqual(len(s.pictures), 1)
        self.assertGreater(psnr(s.pictures[0].rgb, img), 20)


class WefaxTests(unittest.TestCase):

    def _chart(self, h=80):
        yy, xx = np.mgrid[0:h, 0:1810]
        return np.where(((xx // 60 + yy // 20) % 2 == 0) | (np.abs(xx - yy * 20) < 4), 255, 30).astype(np.uint8)

    def test_chart_with_start_phasing_and_stop(self):
        chart = self._chart()
        for lpm, ioc, snr, ppm in ((120, 576, 8, 200), (240, 576, 15, 0), (120, 288, 15, 0)):
            x = add_noise(wefax.encode(chart, lpm, ioc, clock_ppm=ppm, phasing_s=10), snr)
            c = wefax.decode(x, R)
            self.assertIsNotNone(c, (lpm, ioc))
            self.assertEqual((c.lpm, c.ioc), (lpm, ioc))
            self.assertTrue(c.phased and c.stopped)
            self.assertGreaterEqual(c.lines, len(chart) - 1)
            self.assertAlmostEqual(c.slant_ppm, ppm, delta=40)
            ref = chart[:, (np.arange(wefax.pixels(ioc)) * 1810 / wefax.pixels(ioc)).astype(int)]
            n = min(c.lines, len(ref))
            self.assertGreater(psnr(c.gray[:n], ref[:n]), 18, (lpm, ioc))

    def test_tuned_in_halfway(self):
        """No start tone, no phasing: nothing unless the caller says it is a chart."""
        chart = self._chart(40)
        x = wefax.encode(chart, 120, 576, phasing_s=0)
        x = x[int(8 * R):]                                 # after the start tone
        self.assertIsNone(wefax.decode(x, R))
        c = wefax.decode(x, R, lpm=120)
        self.assertGreater(c.lines, 30)
        self.assertFalse(c.phased)


class WefaxStartTests(unittest.TestCase):
    """Start pressed halfway a chart: no start tone, no phasing lines."""

    @staticmethod
    def _chart():
        H, W = 200, 600
        img = np.full((H, W), 250.0)
        img[:, 40:44] = 0                                   # frame
        img[:, ::100] = 70
        img[::40, :] = 70                                   # lat/long grid
        yy, xx = np.mgrid[0:H, 0:W]
        for cx, cy in ((150, 80), (420, 150)):              # isobars
            img[(np.hypot(xx - cx, (yy - cy) * 1.3) % 28) < 1.6] = 20
        return img

    def _midway(self, lpm, ppm):
        x = wefax.encode(self._chart(), lpm=lpm, clock_ppm=ppm)
        cut = int((2 + 5 + 30 + 40 * 60 / lpm) * WORK_RATE) + 777   # 40 lines into the picture
        y = add_noise(x[cut:], 15, np.random.default_rng(5))
        return fm_track(y, WORK_RATE, lo=1100, hi=2700, smooth_n=2)

    def test_forced_finds_speed_and_slant(self):
        for lpm, ppm in ((120, 300), (60, -200)):
            f = self._midway(lpm, ppm)
            self.assertIsNone(wefax.decode_track(f, WORK_RATE))          # no start tone: nothing
            ch = wefax.decode_track(f, WORK_RATE, line_start_s=0.0, forced=True)
            self.assertEqual(ch.lpm, lpm)
            self.assertAlmostEqual(ch.slant_ppm, ppm, delta=40)
            self.assertFalse(ch.phased)
            self.assertTrue(ch.stopped)
            g = ch.gray[5: ch.lines - 5].astype(float)
            top, bottom = (int(np.argmin(h.mean(axis=0))) for h in np.array_split(g, 2))
            self.assertLess(abs(top - bottom), 15, (top, bottom))        # straight: within the frame's own width (12 of 1810 px)

    def test_signal_status(self):
        f = self._midway(120, 0)
        st = wefax.signal_status(f[: 20 * WORK_RATE], WORK_RATE)
        self.assertGreater(st["fax"], 0.8)
        self.assertEqual(st["lpm"], 120)
        self.assertLess(abs(st["white"] - 2300), 40)
        noise = np.random.default_rng(1).normal(0, 0.3, 12 * WORK_RATE)
        st = wefax.signal_status(fm_track(noise, WORK_RATE, lo=1100, hi=2700, smooth_n=2), WORK_RATE)
        self.assertLess(st["fax"], 0.5)
        self.assertIsNone(st["lpm"])

    def test_live_start_button(self):
        from modules.imaging.live import LiveImager
        x = wefax.encode(self._chart(), lpm=120)
        y = x[int(60 * WORK_RATE):].astype(np.float32)
        im = LiveImager("WEFAX", WORK_RATE)
        im.feed(y[: 10 * WORK_RATE])
        snap = im.step()
        self.assertIsNone(snap.result)
        self.assertGreater(snap.status["fax"], 0.8)
        im.force_start()
        im.step()
        im.feed(y[10 * WORK_RATE: 40 * WORK_RATE])
        snap = im.step()
        self.assertTrue(snap.forced)
        self.assertEqual(snap.result.lpm, 120)
        self.assertGreater(snap.result.lines, 40)
        done = []
        im.done.connect(done.append)
        im.finish()                                          # Stop: the chart so far is closed and saved
        snap = im.step()
        self.assertEqual(len(done), 1)
        self.assertGreater(done[0].result.lines, 40)
        snap = im.step()
        self.assertFalse(snap.forced)                        # and it listens for a start tone again

    def test_start_button_turns_into_stop(self):
        from PySide6.QtWidgets import QApplication
        from hud.image_pane import ImagePane
        from hud.strings import t
        from modules.imaging.live import Snapshot
        QApplication.instance() or QApplication([])
        pane = ImagePane()
        pane.set_kind("WEFAX")
        hit = []
        pane.start_clicked.connect(lambda: hit.append("start"))
        pane.stop_clicked.connect(lambda: hit.append("stop"))
        self.assertEqual(pane.start_btn.text(), t("img.start"))
        pane.start_btn.click()
        pane.set_forced(True)
        self.assertEqual(pane.start_btn.text(), t("img.stop"))
        pane.start_btn.click()
        self.assertEqual(hit, ["start", "stop"])
        pane._expect_forced = False
        pane.show_snapshot(Snapshot("WEFAX", forced=True))   # an older snapshot: still Stop pressed
        self.assertEqual(pane.start_btn.text(), t("img.stop"))
        pane.show_snapshot(Snapshot("WEFAX", forced=False))
        self.assertEqual(pane.start_btn.text(), t("img.start"))


class FileTests(unittest.TestCase):

    def test_wav_to_png_command(self):
        from modules.imaging.__main__ import main
        from modules.imaging.files import write_wav
        d = tempfile.mkdtemp()
        wav = os.path.join(d, "sstv.wav")
        write_wav(wav, _up(np.concatenate([np.zeros(R), sstv.encode(_test_rgb(), "Martin M2")]), 4), 48000)
        self.assertEqual(main([wav]), 0)
        png = os.path.join(d, "sstv.png")
        with open(png, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_resample_keeps_tone(self):
        t = np.arange(48000) / 48000
        y = resample(np.sin(2 * np.pi * 1900 * t), 48000)
        f = fm_track(y, R)
        self.assertAlmostEqual(float(np.median(f[1000:-1000])), 1900, delta=3)


if __name__ == "__main__":
    unittest.main()


class PictureUiTests(unittest.TestCase):
    """Decoder window in a picture mode, the live imager, and Listen › Picture modes."""

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from unittest import mock
        self._p = [mock.patch("hud.digi_window.save_config"), mock.patch("hud.listen_common.save_config")]
        for p in self._p:
            p.start()
            self.addCleanup(p.stop)

    def test_live_imager_finishes_a_picture(self):
        from modules.imaging.live import LiveImager
        x = _up(np.concatenate([np.zeros(R), sstv.encode(_test_rgb(), "Robot 36"), np.zeros(R)]), 4)
        li = LiveImager("SSTV", 48000)
        done = []
        li.done.connect(done.append)
        for i in range(0, len(x), 48000 * 4):
            li.feed(x[i:i + 48000 * 4])
            li.step()
        if not done:
            li.step(final=True)
        self.assertEqual(len(done), 1)
        self.assertTrue(done[0].complete)
        self.assertEqual(done[0].result.mode.name, "Robot 36")
        self.assertGreater(done[0].started, 0)

    def _window(self):
        from unittest import mock
        from hud.digi_window import DigiWindow
        from modules.config import AppConfig
        core = mock.Mock()
        core.cfg = AppConfig()
        core.map = None
        w = DigiWindow(core)
        self.addCleanup(w.deleteLater)
        return w

    def test_decoder_picture_mode(self):
        from hud.strings import t
        from modules.imaging.files import write_wav
        from modules.imaging.live import Snapshot
        w = self._window()
        w._mode_btn("SSTV")
        self.assertFalse(w.pic.isHidden())
        self.assertTrue(w.digi_box.isHidden())
        self.assertFalse(w.rx.decode_enabled)
        self.assertEqual(w.cfg.digi_pic_mode, "SSTV")
        self.assertIn("SSTV", w.title.text())
        self.assertTrue(w._mode_btns["SSTV"].isChecked())
        self.assertFalse(w._mode_btns["FT8"].isChecked())
        # a picture half way: the card shows what is decoded, with its parameters
        pic = sstv.decode(sstv.encode(_test_rgb(), "Martin M1"), R)
        pic.lines = 120
        w.pic.show_snapshot(Snapshot("SSTV", pic, 1.0e9, 60.0))
        p = w.pic.param_text()
        self.assertEqual(p[t("img.p.mode")], "Martin M1")
        self.assertIn("44", p[t("img.p.vis")])
        self.assertEqual(p[t("img.p.lines")], "120 / 256")
        self.assertIn("ppm", p[t("img.p.slant")])
        self.assertEqual(w.pic.head.text(), "SSTV · Martin M1")
        # save: a PNG in the picture folder
        name = w._write_pic("SSTV", pic, 1.0e9)
        self.assertTrue(os.path.isfile(os.path.join(w.pic_dir(), name)))
        # a recording
        wav = os.path.join(tempfile.mkdtemp(), "rec.wav")
        write_wav(wav, _up(np.concatenate([np.zeros(R), sstv.encode(_test_rgb(), "Robot 36")]), 4), 48000)
        w.decode_recording(wav, wait=True)
        self.app.processEvents()
        self.assertEqual(w.pic.current_result().mode.name, "Robot 36")
        self.assertIn("rec.wav", w.pic.prog.text())
        # WEFAX picked in the list: that decoder, with the line-speed choice
        w.set_station(7878100, "WEFAX")
        self.assertEqual(w._pic, "WEFAX")
        self.assertFalse(w.pic.lpm.isHidden())
        # back to a digital mode
        w._mode_btn("FT4")
        self.assertEqual(w._pic, "")
        self.assertTrue(w.pic.isHidden())
        self.assertFalse(w.digi_box.isHidden())
        self.assertTrue(w.rx.decode_enabled)
        self.assertEqual(w.rx.mode, "FT4")

    def test_listen_picture_list(self):
        from unittest import mock
        from hud.listen_views import PictureView
        from modules.config import AppConfig
        core = mock.Mock()
        core.cfg, core.sstv = AppConfig(), {}
        v = PictureView(core)
        self.addCleanup(v.deleteLater)
        modes = {r["mode"] for r in v.model.rows}
        self.assertEqual(modes, {"SSTV", "WEFAX"})                      # no APT
        fax = next(r for r in v.all if r["_khz"] == 7880.0)
        d = v.detail(fax)
        self.assertEqual(d["tunes"][0][1], 7878100)                       # 1.9 kHz below the carrier
        self.assertEqual(d["tunes"][0][2], "USB")
        for i, r in enumerate(v.model.rows):                              # the row's Tune button turns green
            self.assertEqual(v.model.tune_hz(i), v.detail(r)["tunes"][0][1])   # on the frequency it tunes to
        self.assertEqual(d["fav"]["mode"], "WEFAX")
        sstv80 = next(r for r in v.all if r["_khz"] == 3730.0)
        self.assertEqual(v.detail(sstv80)["tunes"][0][2], "LSB")
        v.mode.setCurrentIndex(v.mode.findData("WEFAX"))
        v.apply_filter()
        self.assertTrue(all(r["mode"] == "WEFAX" for r in v.model.rows))
