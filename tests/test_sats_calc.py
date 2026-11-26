"""Satellietbanen: geen stapel rekenthreads (bevroren venster) en bruikbare uren-vakjes."""

import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class SatCalcTests(unittest.TestCase):

    def test_many_changes_start_one_worker(self):
        _app()
        from unittest import mock
        from modules.layers import SatelliteLayer
        layer = SatelliteLayer()
        started = threading.Event()
        release = threading.Event()
        calls = []

        def slow_paths():
            calls.append(1)
            started.set()
            release.wait(2)

        with mock.patch.object(layer, "_calc_paths", side_effect=slow_paths):
            before = threading.active_count()
            for i in range(100):                          # zoals de satellietbeheerder bij openen
                layer.set_path_selected({f"SAT{i}"})
            started.wait(2)
            self.assertLessEqual(threading.active_count() - before, 1)   # was: ~100 threads
            release.set()
            end = time.time() + 3
            while layer._jobs["path"][0] and time.time() < end:
                time.sleep(0.02)
        self.assertLessEqual(len(calls), 2)               # 1 ronde + 1 voor alles wat erbij kwam
        self.assertFalse(layer._jobs["path"][0])          # klaar

    def test_narrow_v5_spinbox_gets_wide_and_clickable(self):
        app = _app()
        from PySide6.QtWidgets import QSpinBox, QStyle, QStyleOptionSpinBox, QVBoxLayout, QWidget
        from hud.hudify import SPIN_MIN_W, hudify
        host = QWidget()
        lay = QVBoxLayout(host)
        sp = QSpinBox()
        sp.setRange(0, 24)
        sp.setValue(7)
        sp.setFixedWidth(56)                              # zoals de v5-satellietbeheerder
        lay.addWidget(sp)
        hudify(host)
        host.show()
        app.processEvents()
        self.assertGreaterEqual(sp.width(), SPIN_MIN_W)
        opt = QStyleOptionSpinBox()
        sp.initStyleOption(opt)
        up = sp.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, opt, QStyle.SubControl.SC_SpinBoxUp, sp)
        hit = app.widgetAt(sp.mapToGlobal(up.center()))
        self.assertIs(hit, sp)                            # klik op het pijltje komt bij de spinbox
        host.close()


if __name__ == "__main__":
    unittest.main()
