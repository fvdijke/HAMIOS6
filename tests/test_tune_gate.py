"""Zonder radio (CAT uit of geen antwoord) zijn alle Tune-knoppen grijs; met radio weer bruikbaar."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TuneGateTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.environ.get("HAMIOS6_HOME"):
            raise unittest.SkipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls._patches = [mock.patch("hud.core.NoaaDataManager.refresh"), mock.patch("hud.core.save_config"),
                        mock.patch("modules.config.save_config")]
        for p in cls._patches:
            p.start()
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        from hud.core import Core
        from hud.window import HudWindow
        cls.cfg = AppConfig()
        cls.cat = CatController(cls.cfg)
        cls.core = Core(cls.cfg, cls.cat)
        cls.win = HudWindow(cls.cfg, cat=cls.cat, core=cls.core)
        cls.win.resize(1400, 900)
        cls.win.show()
        for v in ("bands", "console", "sats", "listen", "map"):
            cls.win.dock.select(v)                           # alle schermen opgebouwd
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls):
        from PySide6.QtCore import QEvent
        cls.cat._set_state("off")
        cls.win.close()
        cls.win.deleteLater()
        cls.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        for p in cls._patches:
            p.stop()

    def _buttons(self):
        v = self.win.views
        dop = v["sats"].doppler_w
        return {
            "briefing": v["map"].brief.rows[0].tune,
            "bands": next(iter(v["bands"].rows.values())).try_btn,
            "doppler tune": dop._tune,
            "doppler follow": dop._follow,
        }

    def test_grey_without_radio_and_usable_with_radio(self):
        from hud.listen_common import tune_allowed
        from hud.tune_gate import tune_gate
        gate = tune_gate(self.cat)
        con = self.win.views["console"].station
        lis = self.win.views["listen"].side

        self.cat._set_state("off")
        con._set_enabled(True)                               # station gekozen …
        lis.set_detail({"name": "x", "tunes": [("Tune 7 MHz", 7_000_000, "AM"), ("7.1", 7_100_000, "AM")]})
        for name, b in {**self._buttons(), "console": con.btn_tune, "listen": lis.tune_btn}.items():
            self.assertFalse(b.isEnabled(), f"{name} zou grijs moeten zijn")
            self.assertIn("CAT", b.toolTip())
        self.assertFalse(tune_allowed())                     # getekende knoppen in de lijsten
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        row = self.win.views["map"].brief.rows[0]
        row.rec = object()
        picked = []
        row.picked.connect(picked.append)
        QTest.mouseClick(row.tune, Qt.MouseButton.LeftButton)   # klik op de grijze knop
        self.assertEqual(picked, [])                         # doet niets
        self.assertEqual(row.tune.cursor().shape(), Qt.CursorShape.ArrowCursor)   # geen handje

        self.cat._set_state("offline")                       # poort open, radio antwoordt niet
        self.assertFalse(con.btn_tune.isEnabled())

        self.cat._set_state("online")
        self.assertTrue(gate.ok)
        for name, b in {**self._buttons(), "console": con.btn_tune, "listen": lis.tune_btn}.items():
            self.assertTrue(b.isEnabled(), f"{name} zou bruikbaar moeten zijn")
        self.assertTrue(tune_allowed())
        con._set_enabled(False)                              # geen station gekozen: blijft grijs
        self.assertFalse(con.btn_tune.isEnabled())
        self.cat._set_state("off")


if __name__ == "__main__":
    unittest.main()
