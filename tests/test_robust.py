"""Damaged files, a radio that hesitates or drops out, and other faults found in the review of 6.9.0."""

import datetime as dt
import json
import os
import socket
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _text(path) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _spin(app, until, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if until():
            return True
        time.sleep(0.02)
    return False


class EibiSeasonTests(unittest.TestCase):
    def test_season(self):
        from modules.resources_config import eibi_season, get_eibi_url
        for day, want in (((2026, 12, 31), "b26"), ((2027, 1, 1), "b26"), ((2027, 3, 27), "b26"),
                          ((2027, 3, 28), "a27"), ((2027, 10, 30), "a27"), ((2027, 10, 31), "b27"),
                          ((2030, 1, 5), "b29"), ((2100, 1, 1), "b99")):
            self.assertEqual(eibi_season(dt.date(*day)), want, day)
        self.assertTrue(get_eibi_url(dt.date(2027, 1, 1)).endswith("/sked-b26.csv"))


class DamagedFileTests(unittest.TestCase):
    def setUp(self):
        from modules import config, geometry
        self.C, self.G = config, geometry
        self.dir = tempfile.mkdtemp(prefix="h6cfg_")
        self.file = os.path.join(self.dir, "hamios_config.json")
        for m in (config, geometry):
            p = mock.patch.object(m, "_CONFIG_FILE", self.file)
            p.start()
            self.addCleanup(p.stop)

    def _damage(self):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write('{"callsign": "PA3XYZ", "qth_lat": 52.')

    def _write_backup(self, name, text):
        os.makedirs(os.path.join(self.dir, "backup"), exist_ok=True)
        with open(os.path.join(self.dir, "backup", name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_recovers_from_newest_good_backup(self):
        self._write_backup("hamios_config-20261219.json", '{"callsign": "OLD"}')
        self._write_backup("hamios_config-20261220.json", '{"callsign": "PA3XYZ"}')
        self._write_backup("hamios_config-20261221.json", '{"callsi')
        self._damage()
        cfg = self.C.load_config()
        self.assertEqual(cfg.callsign, "PA3XYZ")
        self.assertTrue(os.path.exists(self.file + ".damaged"))
        cfg.callsign = "PA9NEW"
        self.C.save_config(cfg)
        self.assertEqual(self.C.load_config().callsign, "PA9NEW")

    def test_without_backup_saving_works_again(self):
        self._damage()
        cfg = self.C.load_config()
        cfg.callsign = "PA9NEW"
        self.C.save_config(cfg)
        self.assertEqual(self.C.load_config().callsign, "PA9NEW")

    def test_damaged_while_running(self):
        cfg = self.C.AppConfig()
        cfg.callsign = "PA9NEW"
        self._damage()
        self.C.save_config(cfg)
        self.assertEqual(self.C.load_config().callsign, "PA9NEW")

    def test_window_position_never_replaces_the_settings(self):
        from PySide6.QtCore import QRect
        w = mock.Mock()
        w.geometry.return_value = QRect(1, 2, 3, 4)
        self._damage()
        before = _text(self.file)
        self.G.save_geom(w, "HelpDialog")
        self.assertEqual(_text(self.file), before)
        with open(self.file, "w", encoding="utf-8") as f:
            f.write('{"callsign": "PA3XYZ"}')
        self.G.save_geom(w, "HelpDialog")
        self.assertEqual(json.loads(_text(self.file)),
                         {"callsign": "PA3XYZ", "dialog_geometries": {"HelpDialog": [1, 2, 3, 4]}})

    def test_own_frequencies_are_kept_aside(self):
        from modules import user_freqs as U
        path = os.path.join(self.dir, "freqs.json")
        text = '[{"khz": 7130, "name": "a"}, {"khz": 14'
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        with mock.patch.object(U, "path", lambda: path):
            U.put({"khz": 3500, "name": "new"})
            self.assertEqual([e["khz"] for e in U.load()], [3500])
        self.assertEqual(_text(path + ".damaged"), text)

    def test_history_loses_only_the_damaged_line(self):
        from modules import history as H
        path = os.path.join(self.dir, "history.csv")
        now = dt.datetime.now(dt.timezone.utc)
        with open(path, "w", encoding="utf-8") as f:
            f.write(",".join(H._COLS) + "\n")
            for i in range(100):
                t = (now - dt.timedelta(hours=100 - i)).isoformat()
                f.write(t + (",50" if i == 40 else ",50" * (len(H._COLS) - 1)) + "\n")
        with mock.patch.object(H, "_FILE", path), mock.patch.object(H, "_OLD_FILE", path + ".none"):
            self.assertEqual(len(H.load()), 99)
            H.prune()
            self.assertEqual(len(H.load()), 99)


class FakeRigctld:
    """rigctld over TCP; `slow` seconds are added to the next answer to `slow_cmd`."""

    def __init__(self, port=0):
        self.slow, self.slow_cmd, self.conns = 0.0, "f", []
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            self.conns.append(c)
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        try:
            for raw in c.makefile("rb"):
                line = raw.decode().strip()
                if self.slow and line.startswith(self.slow_cmd):
                    s, self.slow = self.slow, 0.0
                    time.sleep(s)
                if line == "s":
                    c.sendall(b"0\n")
                    time.sleep(0.2)                         # the second line comes later
                    c.sendall(b"VFOA\n")
                elif line == "m":
                    c.sendall(b"RPRT -11\n")
                else:
                    c.sendall(b"14074000\n" if line == "f" else b"-20\n" if line.startswith("l STR") else b"0\n")
        except OSError:
            pass

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)       # wakes accept() on Linux
        except OSError:
            pass
        self.sock.close()
        for c in self.conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            c.close()


class NetRigTests(unittest.TestCase):
    def test_late_answer_is_not_taken_for_the_next_one(self):
        from modules import rig_net as R
        srv = FakeRigctld()
        self.addCleanup(srv.close)
        with mock.patch.object(R, "TIMEOUT_S", 1.0):
            rig = R.NetRig("rigctld", f"127.0.0.1:{srv.port}")
            rig.open()
            srv.slow, srv.slow_cmd = 1.5, "l STR"
            with self.assertRaises(TimeoutError):
                rig.levels()
            for _ in range(4):
                self.assertEqual(rig.read_freq(), 14_074_000)
                self.assertEqual(rig.levels()["strength_db"], -20)
                time.sleep(0.15)
            for _ in range(3):                             # two lines: the second is not left behind
                self.assertEqual(rig._cmd("s"), "0")
                self.assertEqual(rig.read_freq(), 14_074_000)
            self.assertEqual(rig._cmd("m"), "RPRT -11")    # an error is one line: no waiting for a second
            self.assertEqual(rig.read_freq(), 14_074_000)
            rig.close()


class CatReconnectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from hud import cat_controller as CC
        from modules import cat_interface as CI
        from modules import rig_net as R
        from modules.config import AppConfig
        for obj, name, val in ((R, "TIMEOUT_S", 1.0), (CC, "RETRY_S", (0.2,)),
                               (CI.CatInterface, "_POLL_INTERVAL", 0.05)):
            p = mock.patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)
        self.cfg = AppConfig()
        self.cfg.cat_enabled = True
        self.states = []

    def _start(self):
        from hud.cat_controller import CatController
        c = CatController(self.cfg)
        c.state_changed.connect(self.states.append)
        self.addCleanup(lambda: c.stop(wait=True))
        c.start()
        return c

    def _net(self):
        srv = FakeRigctld()
        self.addCleanup(srv.close)
        self.cfg.cat_radio_type = "Hamlib rigctld (TCP)"
        self.cfg.cat_port = f"127.0.0.1:{srv.port}"
        c = self._start()
        self.assertTrue(_spin(self.app, lambda: c.state == "online", 5))
        return srv, c

    def test_one_slow_answer_does_not_lose_the_radio(self):
        srv, c = self._net()
        srv.slow = 1.5
        _spin(self.app, lambda: False, 3)
        self.assertEqual(c.state, "online")
        self.assertNotIn("lost", self.states)

    def test_reconnects_when_rigctld_comes_back(self):
        srv, c = self._net()
        srv.close()
        # "lost" can be over again within one look (RETRY_S is short here): ask whether it was reported
        self.assertTrue(_spin(self.app, lambda: "lost" in self.states, 10))
        _spin(self.app, lambda: False, 0.7)                  # a few attempts that fail
        srv2 = FakeRigctld(srv.port)
        self.addCleanup(srv2.close)
        self.assertTrue(_spin(self.app, lambda: c.state == "online", 8))

    def test_first_connection_is_tried_again(self):
        srv = FakeRigctld()
        port = srv.port
        srv.close()                                          # not started yet when HAMIOS starts
        self.cfg.cat_radio_type, self.cfg.cat_port = "Hamlib rigctld (TCP)", f"127.0.0.1:{port}"
        c = self._start()
        self.assertTrue(_spin(self.app, lambda: "lost" in self.states, 10))
        srv2 = FakeRigctld(port)
        self.addCleanup(srv2.close)
        self.assertTrue(_spin(self.app, lambda: c.state == "online", 8))

    def test_incomplete_settings_are_not_tried_again(self):
        self.cfg.cat_radio_type, self.cfg.cat_port = "Kenwood / Elecraft", ""
        c = self._start()
        self.assertTrue(_spin(self.app, lambda: c.state == "lost", 5))
        _spin(self.app, lambda: False, 0.7)
        self.assertEqual(self.states, ["connecting", "lost"])

    def test_switched_off_stays_off(self):
        srv, c = self._net()
        srv.close()
        # "lost" can be over again within one look (RETRY_S is short here): ask whether it was reported
        self.assertTrue(_spin(self.app, lambda: "lost" in self.states, 10))
        self.cfg.cat_enabled = False
        c.apply_config(self.cfg)
        _spin(self.app, lambda: False, 0.8)
        self.assertEqual(c.state, "off")

    @unittest.skipIf(sys.platform == "win32", "needs a shebang script")
    def test_no_rigctld_left_behind_when_settings_change_while_connecting(self):
        d = tempfile.mkdtemp(prefix="h6rig_")
        pids, exe = os.path.join(d, "pids"), os.path.join(d, "rigctld")
        with open(exe, "w", encoding="utf-8") as f:           # listens, but the radio never answers
            f.write(f"#!{sys.executable}\nimport os, socket, sys, time\n"
                    f"open({pids!r}, 'a').write(str(os.getpid()) + '\\n')\n"
                    "s = socket.socket()\n"
                    "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
                    "s.bind(('127.0.0.1', int(sys.argv[sys.argv.index('-t') + 1])))\ns.listen(5)\ntime.sleep(60)\n")
        os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
        self.cfg.cat_radio_type = "Hamlib (300+ radios)"
        self.cfg.cat_rigctld_path, self.cfg.cat_hamlib_model, self.cfg.cat_port = exe, 1035, "/dev/fake"

        def started():
            try:
                return [int(x) for x in _text(pids).split()]
            except OSError:
                return []

        def alive():
            out = []
            for p in started():
                try:
                    os.kill(p, 0)
                    out.append(p)
                except OSError:
                    pass
            return out
        c = self._start()
        self.assertTrue(_spin(self.app, lambda: len(started()) == 1, 10))
        c.apply_config(self.cfg)
        self.assertTrue(_spin(self.app, lambda: len(started()) == 2, 10))
        self.assertTrue(_spin(self.app, lambda: len(alive()) == 1, 5))
        c.stop(wait=True)
        self.assertTrue(_spin(self.app, lambda: not alive(), 5))


class SdrModeTests(unittest.TestCase):
    def test_mode_changes_while_processing(self):
        import numpy as np
        from modules.sdr.dsp import Demod
        d, errors, stop = Demod(1_000_000), [], threading.Event()
        iq = np.random.default_rng(1).normal(size=(8192, 2)).astype(np.float32).view(np.complex64).ravel()

        def work():
            while not stop.is_set():
                try:
                    d.process(iq)
                except Exception as e:
                    errors.append(repr(e))
        old = sys.getswitchinterval()
        sys.setswitchinterval(1e-5)                           # many thread switches: the race shows quickly
        th = threading.Thread(target=work)
        th.start()
        try:
            for _ in range(60):
                for m in ("WFM", "USB", "WFM", "AM"):
                    d.set(mode=m)
        finally:
            stop.set()
            th.join(5)
            sys.setswitchinterval(old)
        self.assertEqual(errors, [])

    def test_error_goes_away_when_it_works_again(self):
        import numpy as np
        from modules.sdr.engine import SdrEngine
        e, seen = SdrEngine(), []
        fail = [True]

        def process(_iq):
            if fail[0]:
                raise ValueError("x")
            seen.append(1)
        with mock.patch.object(e, "_process", process):
            th = threading.Thread(target=e._run)
            th.start()
            try:
                e._on_iq(np.zeros(4096, np.complex64))
                self.assertTrue(self._wait(lambda: e.error == "ValueError: x"))
                fail[0] = False
                e._on_iq(np.zeros(4096, np.complex64))
                self.assertTrue(self._wait(lambda: seen and e.error == ""))
                e.error = "from the window"                  # not from the DSP thread: stays
                e._on_iq(np.zeros(4096, np.complex64))
                self.assertTrue(self._wait(lambda: len(seen) >= 2))
                self.assertEqual(e.error, "from the window")
            finally:
                e._stop.set()
                th.join(5)

    @staticmethod
    def _wait(fn, seconds=5):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if fn():
                return True
            time.sleep(0.01)
        return False


class SmallTests(unittest.TestCase):
    def test_hashed_callsign_in_the_map_card(self):
        from PySide6.QtGui import QTextDocument
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        from modules.digi.map_layer import DigiStationsLayer
        from modules.layers import _xy
        lay = DigiStationsLayer()
        lay.add("PJ4/K1ABC", 12.2, -68.3, "cq", info={"msg": "<PA3XYZ> PJ4/K1ABC RR73", "mode": "FT8"})
        q, d = _xy(12.2, -68.3), QTextDocument()
        d.setHtml("<br>".join(lay.tooltip_at(q.x(), q.y(), 5)))
        self.assertIn("<PA3XYZ> PJ4/K1ABC RR73", d.toPlainText())

    def test_country_prefix_in_front(self):
        from modules.cty import _base_call
        for call, want in (("M/DL1ABC", "M"), ("M/DL1ABC/P", "M"), ("MM/PA3XYZ", "MM"), ("LH/PA3XYZ", "LH"),
                           ("DL1ABC/M", "DL1ABC"), ("DL1ABC/MM", "DL1ABC"), ("DL1ABC/P", "DL1ABC"),
                           ("PA/DL1ABC", "PA"), ("DL1ABC/PA", "PA"), ("DL1ABC/3", "DL1ABC"), ("PA3XYZ", "PA3XYZ")):
            self.assertEqual(_base_call(call), want, call)


if __name__ == "__main__":
    unittest.main()
