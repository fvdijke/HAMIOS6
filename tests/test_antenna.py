"""Antenna port per band (Settings › CAT): mapping, the warning and the CAT read/set commands."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import antenna_map as AM
from modules.config import AppConfig


class MapTests(unittest.TestCase):
    def setUp(self):
        self.cfg = AppConfig()
        self.cfg.cat_band_antenna = {"80m": 2, "20m": 1}

    def test_expected_per_band(self):
        self.assertEqual(AM.expected(self.cfg, 3_573_000), 2)
        self.assertEqual(AM.expected(self.cfg, 14_074_000), 1)
        self.assertIsNone(AM.expected(self.cfg, 7_074_000))        # band not set
        self.assertIsNone(AM.expected(self.cfg, 9_400_000))        # outside the bands

    def test_mismatch_only_when_known_and_different(self):
        self.assertEqual(AM.mismatch(self.cfg, 3_573_000, 1), ("80m", 2))
        self.assertIsNone(AM.mismatch(self.cfg, 3_573_000, 2))
        self.assertIsNone(AM.mismatch(self.cfg, 3_573_000, None))  # radio does not tell
        self.assertIsNone(AM.mismatch(self.cfg, 7_074_000, 1))     # band not set

    def test_saved_per_frequency_wins_over_band(self):
        AM.remember(self.cfg, 3_573_000, 1)                     # FT8 80 m on ANT 1, the rest of 80 m on ANT 2
        self.assertEqual(AM.for_freq(self.cfg, 3_573_000), 1)
        self.assertEqual(AM.expected(self.cfg, 3_573_000), 1)
        self.assertEqual(AM.expected(self.cfg, 3_700_000), 2)  # other 80 m frequency: the band setting
        self.assertEqual(AM.expected(self.cfg, 9_400_000.0), None)
        AM.remember(self.cfg, 7_100_000, 2)                     # a band without a setting
        self.assertEqual(AM.expected(self.cfg, 7_100_000), 2)
        AM.remember(self.cfg, 3_573_000, None)                  # forget
        self.assertEqual(AM.expected(self.cfg, 3_573_000), 2)

    def test_tuning_switches_to_the_saved_port(self):
        from PySide6.QtCore import QCoreApplication
        QCoreApplication.instance() or QCoreApplication([])
        from hud.core import Core
        core = Core.__new__(Core)                               # only the antenna part
        core.cfg = self.cfg
        core.antenna = 0
        AM.remember(self.cfg, 14_074_000, 2)
        switched = []
        core.set_antenna = lambda p: (switched.append(p), (True, ""))[1]
        core.antenna_changed = mock.Mock()
        core.antenna_warning = mock.Mock()
        Core._on_antenna_read(core, 14_074_000, 1)              # radio on ANT 1, saved: ANT 2
        self.assertEqual(switched, [2])
        switched.clear()
        Core._on_antenna_read(core, 14_074_000, 2)              # already right: nothing
        self.assertEqual(switched, [])

    def test_default_is_empty(self):
        self.assertEqual(AppConfig().cat_band_antenna, {})


class CatTests(unittest.TestCase):
    def setUp(self):
        from modules.cat_interface import CatInterface
        p = mock.patch.object(CatInterface, "connected", new_callable=mock.PropertyMock, return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def _cat(self, kind="yaesu8"):
        import threading
        from modules.cat_interface import CatInterface
        c = CatInterface.__new__(CatInterface)
        c._serial = mock.MagicMock()
        c._net = None
        c._lock = threading.Lock()
        c._log = lambda *a: None
        c._kind = lambda: kind
        return c

    def test_yaesu_read_first_digit_is_the_port(self):
        c = self._cat()
        c._yaesu_raw = lambda cmd: "200" if cmd == "AN0;" else None   # FT-950: AN0 2 0 0;
        self.assertEqual(c.get_antenna(), 2)
        c._yaesu_raw = lambda cmd: None
        self.assertIsNone(c.get_antenna())

    def test_yaesu_set_sends_an(self):
        c = self._cat()
        ok, _ = c.set_antenna(1)
        self.assertTrue(ok)
        c._serial.write.assert_called_with(b"AN01;")


class SavedSetupTests(unittest.TestCase):
    def test_saved_cat_setup_keeps_the_antennas(self):
        import tempfile
        from modules import cat_setups as CS
        with tempfile.TemporaryDirectory() as d, mock.patch.object(CS, "path", lambda: os.path.join(d, "s.json")):
            cfg = AppConfig()
            cfg.cat_band_antenna = {"160m": 2, "80m": 2, "20m": 1}
            CS.save("Shack", cfg)
            cfg.cat_band_antenna = {}
            self.assertTrue(CS.apply(cfg, "Shack"))
            self.assertEqual(cfg.cat_band_antenna, {"160m": 2, "80m": 2, "20m": 1})
            self.assertIn("ANT 2: 160m 80m", CS.describe(CS.load()[0]["values"]))


class AllSourceTests(unittest.TestCase):
    def test_set_all_and_back(self):
        from hud import listen_source as LS
        cfg = AppConfig()
        with mock.patch("modules.config.save_config"):
            LS.bind(cfg)
            hz = [3_573_000, 7_074_000, 14_074_000, None]
            LS.set_all(hz, LS.SDR)
            self.assertTrue(all(LS.source_for(h) == LS.SDR for h in hz if h))
            LS.set_all(hz, LS.CAT)
            self.assertEqual(cfg.listen_source, {})          # CAT is the default: nothing stored


if __name__ == "__main__":
    unittest.main()
