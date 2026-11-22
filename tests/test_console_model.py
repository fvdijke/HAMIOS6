"""Tests voor hud/console_model.py (workable now, vooruitblik, frequentie-invoer)."""

import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.propagation import PropagationEngine
from hud import console_model as CM

NOW = dt.datetime(2026, 11, 22, 13, 36, tzinfo=dt.timezone.utc)
QTH = (51.6, 4.8)


class ConsoleModelTests(unittest.TestCase):

    def test_workable_ranks_dedups_and_skips_non_ham(self):
        raw = [(40.0, -76.0, "K3IE", 21045.0, None, None, "YO9HP"),
               (40.0, -76.0, "K3IE", 21046.0, None, None, "W1AW"),     # zelfde call: laatste telt
               (-33.0, 151.0, "VK2XX", 1840.0, None, None, "ZL1"),
               (35.0, 139.0, "JA1XX", 9420.0, None, None, "X")]        # omroepband → weg
        out = CM.workable(raw, *QTH, PropagationEngine(), now=NOW)
        calls = [w.call for w in out]
        self.assertEqual(sorted(calls), ["K3IE", "VK2XX"])
        k3 = next(w for w in out if w.call == "K3IE")
        self.assertEqual(k3.freq_khz, 21046.0)
        self.assertEqual(k3.band, "15m")
        self.assertTrue(280 <= k3.bearing <= 300)          # NO-Amerika ligt in het WNW
        self.assertGreater(k3.km, 5000)
        self.assertEqual(out, sorted(out, key=lambda w: (-w.pct, -w.km)))

    def test_outlook_length(self):
        o = CM.outlook(*QTH, 40.0, -76.0, "15m", PropagationEngine(), hours=6, now=NOW)
        self.assertEqual(len(o), 12)
        self.assertTrue(all(0 <= v <= 100 for v in o))

    def test_parse_freq(self):
        self.assertEqual(CM.parse_freq("14.074"), 14_074_000)
        self.assertEqual(CM.parse_freq("14074"), 14_074_000)
        self.assertEqual(CM.parse_freq("7,1 MHz"), 7_100_000)
        self.assertEqual(CM.parse_freq("3573 kHz"), 3_573_000)
        self.assertEqual(CM.parse_freq("145.800"), 145_800_000)
        self.assertIsNone(CM.parse_freq("abc"))
        self.assertIsNone(CM.parse_freq("0.01"))


if __name__ == "__main__":
    unittest.main()
