"""CAT uitzetten mag de HUD nooit laten hangen (ook niet als de poort of de
poll-thread vastzit in de driver)."""

import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _SlowSerial:
    """Poort die 2 s nodig heeft om te sluiten (zoals een hangende USB-driver)."""
    is_open = True

    def __init__(self):
        self.closed = threading.Event()

    def close(self):
        time.sleep(2.0)
        self.is_open = False
        self.closed.set()


class CatStopTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def _controller(self):
        from modules.config import AppConfig
        from hud.cat_controller import CatController
        cfg = AppConfig()
        cfg.cat_enabled = True
        c = CatController(cfg)
        c._set_state("online")
        return cfg, c

    def test_disable_returns_immediately_while_poll_thread_holds_lock(self):
        cfg, c = self._controller()
        port = _SlowSerial()
        c._cat._serial = port
        c._cat._lock.acquire()                       # poll-thread 'hangt' met het slot
        try:
            cfg.cat_enabled = False
            t0 = time.monotonic()
            c.apply_config(cfg)
            self.assertLess(time.monotonic() - t0, 0.3)   # GUI wacht niet
            self.assertEqual(c.state, "off")
        finally:
            c._cat._lock.release()
        self.assertTrue(port.closed.wait(6.0))          # poort gaat alsnog dicht

    def test_disconnect_does_not_wait_forever_for_lock(self):
        from modules.cat_interface import CatInterface
        cat = CatInterface(None)
        port = _SlowSerial()
        cat._serial = port
        cat._lock.acquire()                           # nooit vrijgegeven
        t0 = time.monotonic()
        cat.disconnect()
        self.assertLess(time.monotonic() - t0, 6.0)   # max ~3 s slot + 2 s sluiten
        self.assertIsNone(cat._serial)

    def test_reenable_uses_fresh_interface(self):
        cfg, c = self._controller()
        old = c._cat
        old._serial = _SlowSerial()
        cfg.cat_port = ""                             # geen poort: verbinden faalt meteen, geen hardware
        t0 = time.monotonic()
        c.apply_config(cfg)
        self.assertLess(time.monotonic() - t0, 0.3)
        self.assertIsNot(c._cat, old)
        from modules import cat_interface as M
        self.assertIs(M.get_instance(), c._cat)


if __name__ == "__main__":
    unittest.main()
