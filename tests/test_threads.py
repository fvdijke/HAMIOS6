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

    def test_thread_with_widget_parent_survives_widget(self):
        """Thread met een widget als Qt-ouder (azimutale kaart, Doppler, passages …):
        de widget verdwijnt tijdens het werk (CI macOS, 30-11-2026: 'Aborted' in
        azimuthal._RenderThread bij tearDown)."""
        _app()
        from PySide6.QtCore import QThread
        from PySide6.QtWidgets import QWidget
        from modules.qthreads import _LIVE_THREADS, keep_thread_alive

        class Work(QThread):
            def run(self):
                time.sleep(0.4)

        mine = []
        for _ in range(3):
            owner = QWidget()
            th = Work(owner)
            keep_thread_alive(th)
            self.assertIsNone(th.parent())                   # los van de widget
            th.start()
            mine.append(th)
            _wait(30)
            owner.deleteLater()                              # widget weg tijdens het werk
            del owner
            gc.collect()
            _wait(20)
        _wait(800)
        for t in mine:
            self.assertNotIn(t, _LIVE_THREADS)

    def test_late_signal_never_reaches_another_object(self):
        """A layer is no QObject: PySide called its method on freed memory when the signal was still queued
        (CI Linux arm64, 22-12-2026: "'tuple' object has no attribute '_fetch_thread'")."""
        _app()
        import threading
        import modules.layers as L
        from modules.qthreads import keep_thread_alive, weak_slot
        from PySide6.QtCore import QThread
        from PySide6.QtWidgets import QGraphicsItem
        got = []

        class Layer(QGraphicsItem):
            def hit(self):
                got.append((type(self), threading.current_thread()))

        class Work(QThread):
            def run(self):
                pass
        for drop in (False, True) * 20:
            layer, th = Layer(), keep_thread_alive(Work())
            th.finished.connect(weak_slot(layer, "hit"))
            th.start()
            th.wait()                                        # the signal is in the queue now
            if drop:
                del layer
            _wait(5)
        self.assertEqual(got, [(Layer, threading.main_thread())] * 20)
        for cls in (L.DXSpotsLayer, L.PSKReporterLayer):     # and the layers use it
            self.assertIn("weak_slot", cls._fetch.__code__.co_names)

    def test_garbage_is_collected_on_the_gui_thread(self):
        """A QTimer thrown away by a worker thread stays in Qt's list: crash at its next tick."""
        import threading
        import weakref
        from modules.qthreads import gc_on_gui_thread
        app, was = _app(), gc.isenabled()
        where = []

        class Node:
            pass

        def work():
            for _ in range(20_000):
                n = Node()
                n.me = n
                n.data = [n]
                if len(where) == 0 and _ == 0:
                    weakref.finalize(n, lambda: where.append(threading.current_thread()))
        timer = gc_on_gui_thread(app)
        try:
            self.assertFalse(gc.isenabled())
            t = threading.Thread(target=work)
            t.start()
            t.join()
            self.assertEqual(where, [])                      # not in the worker
            _wait(2500)
            self.assertEqual(where, [threading.main_thread()])
        finally:
            timer.stop()
            timer.deleteLater()
            if was:
                gc.enable()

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
