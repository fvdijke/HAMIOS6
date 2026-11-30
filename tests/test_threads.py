"""Achtergrondthreads overleven het opruimen van hun laag (crash in CI, 29-11-2026).

Een ophaalthread (DX, PSK) zonder Qt-ouder werd alleen door zijn laag vastgehouden.
Verdween de laag tijdens een netwerkverzoek, dan ruimde Python de QThread op terwijl
hij liep en brak Qt het hele proces af (access violation / segfault). Gaat het weer
mis, dan stopt de testrun hier hard — met deze testnaam in de log (-v, faulthandler).
"""

import gc
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _wait(ms: int):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FetchThreadLifetimeTests(unittest.TestCase):

    def test_layer_deleted_while_fetch_runs(self):
        _app()
        import modules.layers as L

        class SlowDX(L._DXFetchThread):
            def run(self):                 # netwerkverzoek nabootsen
                time.sleep(0.4)
                self.spots_ready.emit([])

        class SlowPSK(L._PSKFetchThread):
            def run(self):
                time.sleep(0.4)
                self.ready.emit(None)

        with mock.patch.dict(os.environ, {"HAMIOS_OFFLINE": "0"}), \
             mock.patch.object(L, "_DXFetchThread", SlowDX), \
             mock.patch.object(L, "_PSKFetchThread", SlowPSK):
            mine = []
            for _ in range(3):
                dx, psk = L.DXSpotsLayer(), L.PSKReporterLayer()
                dx._timer.stop()
                psk._timer.stop()
                dx._fetch()
                psk._fetch()
                mine += [dx._fetch_thread, psk._fetch_thread]
                self.assertIn(dx._fetch_thread, L._LIVE_THREADS)   # vastgehouden, ook zonder laag
                self.assertIn(psk._fetch_thread, L._LIVE_THREADS)
                _wait(50)
                del dx, psk                                  # laag weg tijdens het ophalen
                gc.collect()
            _wait(900)                                       # threads lopen af; antwoord wordt genegeerd
        for t in mine:                                       # daarna weer losgelaten
            self.assertNotIn(t, L._LIVE_THREADS)

    def test_no_live_fetch_in_tests(self):
        """run_tests.py zet HAMIOS_OFFLINE: DX en PSK gaan dan niet naar buiten."""
        _app()
        import modules.layers as L
        with mock.patch.dict(os.environ, {"HAMIOS_OFFLINE": "1"}):
            dx, psk = L.DXSpotsLayer(), L.PSKReporterLayer()
            dx._fetch()
            psk._fetch()
            self.assertIsNone(dx._fetch_thread)
            self.assertIsNone(psk._fetch_thread)


if __name__ == "__main__":
    unittest.main()
