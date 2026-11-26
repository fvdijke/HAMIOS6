"""Afsluiten reageert direct, ook als de radio of een download even niet antwoordt."""

import os
import sys
import time
import unittest

_KEEP: list = []          # Cores leven door tot het einde (zoals in het programma)
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class ExitFastTests(unittest.TestCase):

    def test_close_does_not_wait_for_radio_or_downloads(self):
        if not os.environ.get("HAMIOS6_HOME"):
            self.skipTest("alleen via run_tests.py (HAMIOS6_HOME)")
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        slow = lambda *a, **k: time.sleep(5)                       # noqa: E731
        with mock.patch("hud.core.NoaaDataManager.refresh"), \
                mock.patch("hud.core.save_config"), mock.patch("modules.config.save_config"), \
                mock.patch("hud.window.save_config") as saved:
            from modules.config import AppConfig
            from hud.cat_controller import CatController
            from hud.core import Core
            from hud.window import HudWindow
            cfg = AppConfig()
            cat = CatController(cfg)
            core = Core(cfg, cat)
            _KEEP.append(core)         # niet opruimen tijdens de testrun (threads/timers)
            w = HudWindow(cfg, cat=cat, core=core)
            w.show()
            app.processEvents()
            with mock.patch.object(cat, "stop", side_effect=slow), \
                    mock.patch.object(type(core.wspr), "wait", side_effect=slow), \
                    mock.patch.object(type(core.iono), "wait", side_effect=slow), \
                    mock.patch.object(type(core.map._lightning._worker), "stop", side_effect=slow):
                t0 = time.time()
                w.close()
                took = time.time() - t0
            self.assertLess(took, 2.0)                              # was tot ~9 s
            self.assertFalse(w.isVisible())
            saved.assert_called()                                   # instellingen bewaard
            self.assertFalse(core.wspr._running)                    # stopsignaal gegeven
            self.assertFalse(core.iono._running)
            w.deleteLater()
            app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    unittest.main()
