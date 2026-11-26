"""Pariteit: elk v5-paneel en elke v5-kopbalkknop heeft een plek in HAMIOS 6."""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hud import parity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(name):
    with open(os.path.join(ROOT, "modules", name), encoding="utf-8") as f:
        return f.read()


class ParityTests(unittest.TestCase):

    def test_every_v5_panel_has_a_home(self):
        src = _src("mainwindow.py")
        body = src[src.index("def _build_panels"):src.index("def _build_worldmap_panel")]
        pids = set(re.findall(r'pid == "(\w+)"', body))
        self.assertGreater(len(pids), 20)
        self.assertEqual(pids - set(parity.V5_PANELS), set())

    def test_every_v5_header_control_has_a_home(self):
        src = _src("header.py")
        ctrls = set(re.findall(r"self\._(btn_\w+|spin_\w+)\s*=", src))
        self.assertGreater(len(ctrls), 8)
        self.assertEqual(ctrls - set(parity.V5_HEADER), set())

    def test_refresh_interval_is_a_setting(self):
        # sinds 6.0.5 in Instellingen → Resources (bronnenpaneel), samen met de andere bronnen
        from hud import settings_schema as SS
        from hud import sources as SRC
        self.assertIn("sources", [s.extra for tab in SS.build() for s in tab.sections])
        self.assertIn("noaa", SRC.BY_KEY)


if __name__ == "__main__":
    unittest.main()
